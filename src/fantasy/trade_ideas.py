# -*- coding: utf-8 -*-
"""Takas önerileri: ADP kıyasındaki Sell high / Buy low sinyallerini lig kadrolarıyla eşleştirir.

Fikir "algı farkından" yararlanmak: rakip menajer oyuncuyu ŞU ANKİ üretimine (sezon başından bugüne, STD) göre
değerlendirir, biz ise sezonun kalanına (ROS, güncellenmiş projeksiyon) bakarız.
  Satılacak (sell_high): bizim kadromuzda, şimdiki sırası projeksiyonun çok üstünde.
  Alınacak (buy_low)   : başka kadroda, şimdiki sırası projeksiyonun çok altında.

Paketler (verilen × alınan): 1×1, 2×1, 1×2, 3×2, 2×3 — tek takas ortağıyla.
Sıra toplanamaz; paketler DEĞER toplar. Değer = yedek seviyesinin üstü (VOR): oyuncunun değeri − lig havuzunun
hemen dışındaki oyuncunun değeri, altı 0 (yedek seviyesindeki oyuncu bırakılır, takasa katkısı yok). Böylece 2'ye 1'de
fazla gelen kadro yerinin maliyeti de doğal olarak ~0'dır; yine de fazla oyuncu alan taraf için kadrosundan bırakacağı
en zayıf oyuncuların ROS VOR'u kazançtan düşülür. Birim: ilk turun son oyuncusunun (sıra = takım sayısı) ROS VOR'u
(format ne olursa olsun 1.0 ≈ "bir birinci tur oyuncusu"). Yıldız primi YALNIZ bizim ROS ölçümüzde: birimli VOR STAR_EXP üssüyle büyütülür — iki orta oyuncu bir yıldız etmez,
üs 1.0 iken 2×1'ler yıldızı iki yedeğe veren gerçek dışı takaslar öneriyordu. Rakibin "adil görünür" ölçüsü ise
doğrusal toplamdır (menajerler değerleri toplar; primi bu tarafa da koymak 2×1'i imkânsız kılıyordu, çünkü hiçbir rakip
yıldızını iki orta oyuncuya vermez). Fırsat tam bu fark: rakip toplar, biz yıldıza daha çok değer biçeriz.

Bir paket önerilir eğer:
  - net ROS kazancımız ≥ MIN_GAIN (birim),
  - karşı taraf için adil görünür: verdiğimizin STD toplamı ≥ aldığımızın STD toplamı / PERCEIVED_SLACK,
  - içinde en az bir sinyal var (aldıklarımızda buy_low ya da verdiklerimizde sell_high).
Puan = net kazanç + SIGNAL_BONUS × sinyal sayısı. Bu yalnız aday üretir; kararı takas analizörü verir (iki kadroyla
aynı sezonları oynatır, src/fantasy/trade.py). Eşikler sezgisel, backtest edilmedi.
"""

from __future__ import annotations

from itertools import combinations

import pandas as pd

from src.fantasy.adp_compare import log_edge

SHAPES = ((1, 1), (2, 1), (1, 2), (3, 2), (2, 3))   # (verilen, alınan)
PER_SHAPE = 4               # şekil başına en fazla öneri
MAX_IDEAS = 20            # = şekil sayısı × PER_SHAPE: genel sınır hiçbir şekli kesmesin (2×1 puan sıralamasında hep geride kalıyordu)
MAX_PER_PLAYER = 2          # aynı oyuncu, AYNI ŞEKİL içinde en fazla kaç öneride (genel sayılsa büyük paketler küçükleri tüketirdi)
PERCEIVED_SLACK = 1.10      # verilenin şimdiki değeri alınanınkinin %10 eksiğine kadar "adil görünür"
MIN_GAIN = 0.05             # net ROS kazancı, birinci tur oyuncusu birimiyle
SIGNAL_BONUS = 0.10
STAR_EXP = 1.5              # yıldız primi (birimli VOR ** üs)
GIVE_POOL = 10              # kendi kadromuzdan aday (şimdiki değere göre en iyi N)
GET_POOL = 8                # her rakipten aday (ROS değerine göre en iyi N)
MAX_TARGETS = 12


def _clean(rows: pd.DataFrame) -> pd.DataFrame:
    d = rows[rows["PLAYER_ID"].notna()].copy()
    d["PLAYER_ID"] = d["PLAYER_ID"].astype(int)
    return d.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")


def _int(v):
    return None if pd.isna(v) else int(round(float(v)))


def signal_map(rows: pd.DataFrame, rostered: set[int]) -> dict[int, dict]:
    """Kadrolardaki oyuncular için sinyal / karar özeti (oyuncu satırlarındaki etiketler için)."""
    d = _clean(rows)
    out = {}
    for pid in rostered:
        if pid not in d.index:
            continue
        r = d.loc[pid]
        sig = r["SIGNAL"] if isinstance(r["SIGNAL"], str) else None
        if sig is None and r["VERDICT"] not in ("steal", "bust", "undrafted"):
            continue
        out[pid] = {"signal": sig, "verdict": r["VERDICT"], "std_rank": _int(r["STD_RANK"]),
                    "ros_rank": _int(r["ROS_RANK"]), "adp": None if pd.isna(r["adp"]) else round(float(r["adp"]), 1)}
    return out


def _vor(values: pd.Series, n_pool: int) -> pd.Series:
    """Değer − yedek seviyesi (havuz dışındaki ilk oyuncu), altı 0."""
    v = values.dropna().sort_values(ascending=False)
    if v.empty:
        return values * 0.0
    repl = float(v.iloc[min(n_pool, len(v) - 1)])
    return (values - repl).clip(lower=0.0).fillna(0.0)


def trade_ideas(rows: pd.DataFrame, rosters: dict[int, list[int]], slot: int, n_pool: int | None = None,
                teams: int | None = None, shapes=SHAPES) -> dict:
    """rows: adp_compare.compare()["rows"] (STD_VALUE, ROS_VALUE dahil); rosters: slot → oyuncu id listesi.
    n_pool: lig havuzu (takım × kadro); yoksa kadroların toplamı. Dönüş: {"sell_high", "buy_low", "ideas"}."""
    d = _clean(rows)
    owner = {p: t for t, r in rosters.items() for p in r}
    teams = teams or len(rosters)
    n_pool = n_pool or sum(len(r) for r in rosters.values())
    ros = _vor(d["ROS_VALUE"], n_pool) if "ROS_VALUE" in d else pd.Series(0.0, index=d.index)
    std = _vor(d["STD_VALUE"], n_pool) if "STD_VALUE" in d else pd.Series(0.0, index=d.index)
    unit = float(ros.sort_values(ascending=False).iloc[min(teams, len(ros)) - 1]) if len(ros) else 1.0
    unit = unit if unit > 0 else 1.0
    ros, std = (ros / unit) ** STAR_EXP, std / unit

    def sig(p):
        return d.at[p, "SIGNAL"] if p in d.index and isinstance(d.at[p, "SIGNAL"], str) else None

    def ranked(p):
        return p in d.index and not pd.isna(d.at[p, "ROS_RANK"]) and not pd.isna(d.at[p, "STD_RANK"])

    def brief(p):
        r = d.loc[p]
        return {"player_id": int(p), "owner": owner.get(p), "std_rank": _int(r["STD_RANK"]), "ros_rank": _int(r["ROS_RANK"]),
                "adp": None if pd.isna(r["adp"]) else round(float(r["adp"]), 1), "verdict": r["VERDICT"], "signal": sig(p),
                "std_value": round(float(std.get(p, 0.0)), 3), "ros_value": round(float(ros.get(p, 0.0)), 3),
                "gap": round(float(log_edge(r["ROS_RANK"], r["STD_RANK"])), 3)}

    mine_all = [p for p in rosters.get(slot, []) if ranked(p)]
    sells = sorted((p for p in mine_all if sig(p) == "sell_high"), key=lambda p: -float(log_edge(d.at[p, "ROS_RANK"], d.at[p, "STD_RANK"])))
    buys = sorted((p for p in owner if owner[p] != slot and ranked(p) and sig(p) == "buy_low"), key=lambda p: float(d.at[p, "ROS_RANK"]))

    give_pool = sorted(mine_all, key=lambda p: -float(std.get(p, 0.0)))[:GIVE_POOL]
    give_pool = [p for p in give_pool if std.get(p, 0.0) > 0 or ros.get(p, 0.0) > 0]

    R = {p: float(ros.get(p, 0.0)) for p in owner}
    S = {p: float(std.get(p, 0.0)) for p in owner}
    SELL = {p for p in owner if sig(p) == "sell_high"}
    BUY = {p for p in owner if sig(p) == "buy_low"}
    left_sorted = {}                                    # verilen küme → kalan kadronun ROS değerleri (artan)
    cands = []
    for partner, roster in rosters.items():
        if partner == slot:
            continue
        get_pool = sorted((p for p in roster if ranked(p) and R[p] > 0), key=lambda p: -R[p])[:GET_POOL]
        get_combos = {n: [(t, sum(R[p] for p in t), sum(S[p] for p in t), sum(p in BUY for p in t))
                          for t in combinations(get_pool, n)] for n in {b for _, b in shapes}}
        for n_give, n_get in shapes:
            for g in combinations(give_pool, n_give):
                g_ros, g_std = sum(R[p] for p in g), sum(S[p] for p in g)
                g_sig = sum(p in SELL for p in g)
                extra = n_get - n_give
                drop = 0.0
                if extra > 0:                           # kalan kadronun en zayıf `extra` oyuncusu bırakılır
                    if g not in left_sorted:
                        left_sorted[g] = sorted(R.get(p, 0.0) for p in rosters[slot] if p not in g)
                    drop = sum(left_sorted[g][:extra])
                for t, t_ros, t_std, t_sig in get_combos[n_get]:
                    if not (g_sig or t_sig) or g_std * PERCEIVED_SLACK < t_std:
                        continue
                    net = t_ros - g_ros - drop
                    if net < MIN_GAIN:
                        continue
                    cands.append((net + SIGNAL_BONUS * (g_sig + t_sig), net, g, t, partner, t_std, g_std))

    ideas, per_player, per_shape, seen = [], {}, {}, set()
    for score, net, g, t, partner, t_std, g_std in sorted(cands, key=lambda x: -x[0]):
        shape = f"{len(g)}x{len(t)}"
        if per_shape.get(shape, 0) >= PER_SHAPE or any(per_player.get((shape, p), 0) >= MAX_PER_PLAYER for p in g + t):
            continue
        key = (frozenset(g), frozenset(t))
        if key in seen:
            continue
        seen.add(key)
        per_shape[shape] = per_shape.get(shape, 0) + 1
        for p in g + t:
            per_player[(shape, p)] = per_player.get((shape, p), 0) + 1
        ideas.append({"give": [int(p) for p in g], "get": [int(p) for p in t], "partner": partner, "shape": shape,
                      "kind": "sell_high" if any(sig(p) == "sell_high" for p in g) else "buy_low",
                      "ros_gain": round(net, 3), "score": round(score, 3),
                      "give_now": round(g_std, 3), "get_now": round(t_std, 3),
                      "give_info": [brief(p) for p in g], "get_info": [brief(p) for p in t]})
        if len(ideas) >= MAX_IDEAS:
            break
    ideas.sort(key=lambda i: -i["score"])
    return {"sell_high": [brief(p) for p in sells], "buy_low": [brief(p) for p in buys[:MAX_TARGETS]], "ideas": ideas,
            "shapes": [f"{a}x{b}" for a, b in shapes], "unit_note": "Values are rest-of-season value over replacement, "
            "in units of the last first-round player."}
