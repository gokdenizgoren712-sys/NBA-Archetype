# -*- coding: utf-8 -*-
"""Takas önerileri: ADP kıyasındaki Sell high / Buy low sinyallerini lig kadrolarıyla eşleştirir.

Fikir "algı farkından" yararlanmak: rakip menajer oyuncuyu ŞU ANKİ sırasına (sezon başından bugüne, STD) göre
değerlendirir, biz ise sezonun kalanına (ROS, güncellenmiş projeksiyon) bakarız.
  Satılacak (sell_high): bizim kadromuzda, şimdiki sırası projeksiyonun çok üstünde.
  Alınacak (buy_low)   : başka kadroda, şimdiki sırası projeksiyonun çok altında.
Öneri (S → T, 1'e 1): T her zaman buy_low; S kadromuzdaki herhangi bir oyuncu olabilir (sell_high olanlar SELL_BONUS ile
öne çıkar — elit kadrolarda sell_high çıkmaz, yine de "ucuza al" fırsatı kalır). T'nin ROS sırası S'ninkinden iyi (biz kazanırız) ve S'nin şimdiki sırası T'ninkinden kötü değil
(karşı taraf "daha iyi oyuncu alıyorum" diye görür). Puan = ROS kazancı, log2 ölçeğinde (adp_compare.log_edge).
Bu yalnız aday üretir; kararı takas analizörü verir (iki kadroyla aynı sezonları oynatır, src/fantasy/trade.py).
"""

from __future__ import annotations

import pandas as pd

from src.fantasy.adp_compare import log_edge

MAX_IDEAS = 8
MAX_PER_PLAYER = 2          # aynı satılacak oyuncu için en fazla kaç öneri
PERCEIVED_SLACK = 1.10      # S'nin şimdiki sırası T'ninkinin %10 kötüsüne kadar "adil görünür"
MAX_TARGETS = 12
SELL_BONUS = 0.25           # satılacak oyuncu sell_high ise puana eklenir (log2 birimi)


def _clean(rows: pd.DataFrame) -> pd.DataFrame:
    d = rows[rows["PLAYER_ID"].notna()].copy()
    d["PLAYER_ID"] = d["PLAYER_ID"].astype(int)
    return d.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")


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


def _int(v):
    return None if pd.isna(v) else int(round(float(v)))


def trade_ideas(rows: pd.DataFrame, rosters: dict[int, list[int]], slot: int) -> dict:
    """rows: adp_compare.compare()["rows"]; rosters: slot → oyuncu id listesi.
    Dönüş: {"sell_high": [...], "buy_low": [...], "ideas": [...]} — id + sıralar + sahip slotu."""
    d = _clean(rows)
    owner = {p: t for t, r in rosters.items() for p in r}
    mine = [p for p in rosters.get(slot, []) if p in d.index]

    def has(p, sig):
        return p in d.index and d.at[p, "SIGNAL"] == sig and not pd.isna(d.at[p, "ROS_RANK"]) and not pd.isna(d.at[p, "STD_RANK"])

    def brief(p):
        r = d.loc[p]
        return {"player_id": int(p), "owner": owner.get(p), "std_rank": _int(r["STD_RANK"]), "ros_rank": _int(r["ROS_RANK"]),
                "adp": None if pd.isna(r["adp"]) else round(float(r["adp"]), 1), "verdict": r["VERDICT"],
                "gap": round(float(log_edge(r["ROS_RANK"], r["STD_RANK"])), 3)}

    sells = sorted((p for p in mine if has(p, "sell_high")), key=lambda p: -float(log_edge(d.at[p, "ROS_RANK"], d.at[p, "STD_RANK"])))
    buys = sorted((p for p in owner if owner[p] != slot and has(p, "buy_low")), key=lambda p: float(d.at[p, "ROS_RANK"]))

    ideas, per = [], {}
    cands = []
    ranked = [p for p in mine if not pd.isna(d.at[p, "ROS_RANK"]) and not pd.isna(d.at[p, "STD_RANK"])]
    for s in ranked:
        for t in buys:
            ros_s, ros_t = float(d.at[s, "ROS_RANK"]), float(d.at[t, "ROS_RANK"])
            std_s, std_t = float(d.at[s, "STD_RANK"]), float(d.at[t, "STD_RANK"])
            if ros_t >= ros_s or std_s > std_t * PERCEIVED_SLACK:
                continue
            gain = float(log_edge(ros_s, ros_t))
            cands.append((gain + (SELL_BONUS if s in sells else 0.0), gain, s, t))
    for _, gain, s, t in sorted(cands, key=lambda x: -x[0]):
        if per.get(s, 0) >= MAX_PER_PLAYER or any(i["get"] == t for i in ideas):
            continue
        per[s] = per.get(s, 0) + 1
        ideas.append({"give": int(s), "get": int(t), "partner": owner[t], "ros_gain": round(gain, 3),
                      "kind": "sell_high" if s in sells else "buy_low",
                      "give_info": brief(s), "get_info": brief(t)})
        if len(ideas) >= MAX_IDEAS:
            break
    return {"sell_high": [brief(p) for p in sells], "buy_low": [brief(p) for p in buys[:MAX_TARGETS]], "ideas": ideas}
