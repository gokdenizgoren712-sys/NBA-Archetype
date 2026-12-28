# -*- coding: utf-8 -*-
"""Deal or Dunk — kutular, banker teklifleri, karar anı. (TV formatının adı/görseli kullanılmaz.)

Classic: 26 kutu; her kutuda bir oyuncu-sezon (arketip rozeti açık, DEĞER gizli). Değer 1-1000, overall persantilinden
`1 + 999 · pct^4` eğrisiyle (az sayıda yıldız çok değerli, kutuların çoğu düşük). Kutular tabakalı seçilir
(1 süper yıldız, 2 yüksek, 4 iyi, 8 orta, 11 düşük) — değer dağılımı hep "TV benzeri" kalsın diye.
Biri senin kutun. Tur planı 6,5,4,3,2,1,1,1,1: her turdan sonra banker somut bir oyuncu-sezon teklif eder
(değeri ≈ kalan kutuların beklenen değeri × tur katsayısı; katsayı 0.35 → 0.95). Deal = teklifi al ve bitir, Dunk = devam.
Son turdan sonra iki kutu kalır: takas (swap) ya da koru (keep). Skor = elinde kalan oyuncunun değeri.

Lineup modu: 5 kısa tur (PG, SG, SF, PF, C); her turda o pozisyondan 10 kutu (plan 3,2,1,1,1), aynı banker mantığı
(teklif aynı pozisyondan). Final skor = elde kalan 5 oyuncunun lineup uyum skoru (C ile aynı motor, ×100); toplam değer
DEĞİL — yalnızca değer kovalamak kaybettirebilir. "Par" = bu kutulardan seçilen 300 rastgele lineup'ın medyanı.

Durum sunucuda tutulur (api/arcade.py `deal_sessions`); kapalı kutuların değeri hiçbir yanıtta yer almaz, yalnızca
açılan kutular ve oyun bitince tüm tahta gösterilir. Saf mantık burada: durum sözlüğü ↔ eylem → yeni durum.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.arcade.common import rng

GAME = "deal"
MODES = ("daily", "practice")
MIN_GP, MIN_MPG = 40, 20
MULTI_TEAM = {"2TM", "3TM", "4TM", "5TM", "TOT"}
VALUE_POW = 4.0
COEF_LO, COEF_HI = 0.35, 0.95

# (persantil alt, üst, kaç kutu) — toplam 26
STRATA = [(0.995, 1.0001, 1), (0.95, 0.995, 2), (0.80, 0.95, 4), (0.40, 0.80, 8), (0.0, 0.40, 11)]
CLASSIC = {"boxes": 26, "plan": [6, 5, 4, 3, 2, 1, 1, 1, 1]}
LINEUP_POS = ["PG", "SG", "SF", "PF", "C"]
LINEUP_STRATA = [(0.97, 1.0001, 1), (0.85, 0.97, 2), (0.50, 0.85, 3), (0.0, 0.50, 4)]   # pozisyon içi persantil, toplam 10
LINEUP = {"boxes": 10, "plan": [3, 2, 1, 1, 1]}
PAR_SAMPLES = 300
VARIANTS = ("classic", "lineup")


def game_name(variant: str) -> str:
    return GAME if variant == "classic" else f"{GAME}-lineup"


def build_pool(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Oyuncu-sezon havuzu: GP>=40, MIN>=20, çok takımlı satır yok; `value` (1-1000) ve `pct` eklenir."""
    from score_compat import assign_pos5
    keep_core = ["PLAYER_NAME", "SEASON", "TEAM_ABBREVIATION", "POSITION", "GP", "MIN", "AST", "REB", "PTS", "overall_score", "primary_arch"]
    parts = []
    for f in frames:
        if f is None or not len(f):
            continue
        parts.append(f[[c for c in f.columns if c in keep_core or c.startswith("score_")]])
    d = pd.concat(parts, ignore_index=True)
    d = d[(d["GP"] >= MIN_GP) & (d["MIN"] >= MIN_MPG) & ~d["TEAM_ABBREVIATION"].isin(MULTI_TEAM)]
    d = d[d["overall_score"].notna() & d["primary_arch"].notna()]
    d = d.drop_duplicates(["PLAYER_NAME", "SEASON"]).sort_values(["SEASON", "PLAYER_NAME"]).reset_index(drop=True)
    d["POS5"] = assign_pos5(d)
    d["pct"] = d["overall_score"].rank(pct=True)
    d["pos_pct"] = d.groupby("POS5")["overall_score"].rank(pct=True)
    d["value"] = (1 + 999 * d["pct"] ** VALUE_POW).round().astype(int)
    return d


def card(pool: pd.DataFrame, i: int, reveal: bool = False) -> dict:
    """Kutu/oyuncu kartı. `card` = PlayerCard şekli. overall_score (kutunun DEĞERİNİ belirleyen tek girdi) yalnızca
    reveal=True iken konur — kapalı kutuda kartın rating'i "?" kalır, değer sızmaz."""
    r = pool.iloc[i]
    pc = {"PLAYER_NAME": r["PLAYER_NAME"], "TEAM_ABBREVIATION": r["TEAM_ABBREVIATION"], "POSITION": r["POS5"],
          "primary_arch": r["primary_arch"], "GP": int(r["GP"]), "SEASON": r["SEASON"]}
    for k in ("PTS", "REB", "AST"):
        if k in r.index and not pd.isna(r[k]):
            pc[k] = round(float(r[k]), 1)
    if reveal:
        pc["overall_score"] = round(float(r["overall_score"]), 3)
    return {"name": r["PLAYER_NAME"], "season": r["SEASON"], "team": r["TEAM_ABBREVIATION"], "arch": r["primary_arch"],
            "pos": r["POS5"], "card": pc}


def coef(round_i: int, n_rounds: int) -> float:
    return COEF_LO if n_rounds <= 1 else COEF_LO + (COEF_HI - COEF_LO) * round_i / (n_rounds - 1)


def stage_boxes(pool: pd.DataFrame, key: str, stage: int = 0, variant: str = "classic") -> list[int]:
    """Aşamanın kutu havuz-indeksleri: tabakalı, tekil oyuncu adı, tohumlu karışık sıra. Deterministik.
    Lineup: yalnızca aşamanın pozisyonundan, pozisyon içi persantile göre tabakalı."""
    r = rng(GAME, "boxes", key, stage)
    if variant == "lineup":
        col, strata = pool["pos_pct"].to_numpy(), LINEUP_STRATA
        in_pos = (pool["POS5"] == LINEUP_POS[stage]).to_numpy()
    else:
        col, strata = pool["pct"].to_numpy(), STRATA
        in_pos = np.ones(len(pool), dtype=bool)
    names = pool["PLAYER_NAME"].to_numpy()
    chosen: list[int] = []
    used: set = set()
    for lo, hi, n in strata:
        cand = [int(i) for i in np.nonzero((col >= lo) & (col < hi) & in_pos)[0]]
        r.shuffle(cand)
        got = 0
        for i in cand:
            if names[i] in used:
                continue
            used.add(names[i])
            chosen.append(i)
            got += 1
            if got == n:
                break
    r.shuffle(chosen)
    return chosen


def banker_offer(pool: pd.DataFrame, key: str, stage: int, boxes: list[int], remaining_values: list[int],
                 round_i: int, n_rounds: int, taken: set, pos: str | None = None) -> dict:
    """Somut teklif: kutularda olmayan, daha önce teklif edilmemiş oyuncu-sezon; değeri hedefe en yakın.
    hedef = kalan kutuların beklenen değeri × tur katsayısı."""
    target = float(np.mean(remaining_values)) * coef(round_i, n_rounds)
    names_in = {pool.at[i, "PLAYER_NAME"] for i in boxes}
    vals = pool["value"].to_numpy()
    names = pool["PLAYER_NAME"].to_numpy()
    order = np.argsort(np.abs(vals - target), kind="stable")
    ok_pos = (pool["POS5"] == pos).to_numpy() if pos else None
    r = rng(GAME, "offer", key, stage, round_i)
    near = []
    for i in order:
        i = int(i)
        if i in taken or names[i] in names_in or (ok_pos is not None and not ok_pos[i]):
            continue
        near.append(i)
        if len(near) == 5:
            break
    pick = r.choice(near[:3])                                    # en yakın 3'ten tohumlu seçim: yine de hedefe yakın, hep aynı oyuncu değil
    return {"idx": pick, "value": int(vals[pick]), "target": round(target, 1)}


# ── Durum makinesi ──────────────────────────────────────────────────────────

def new_state(variant: str, key: str) -> dict:
    return {"v": variant, "key": key, "stage": 0, "phase": "pick", "mine": None, "opened": [], "round": 0, "left": 0,
            "offer": None, "offered": [], "results": []}


def _plan(state) -> list[int]:
    return LINEUP["plan"] if state["v"] == "lineup" else CLASSIC["plan"]


def _boxes(pool, state) -> list[int]:
    return stage_boxes(pool, state["key"], state["stage"], state["v"])


def _pos(state) -> str | None:
    return LINEUP_POS[state["stage"]] if state["v"] == "lineup" else None


def _remaining(pool, state, boxes) -> list[int]:
    gone = set(state["opened"])
    return [int(pool.at[boxes[b], "value"]) for b in range(len(boxes)) if b not in gone]


def act(pool: pd.DataFrame, state: dict, action: str, box: int | None = None) -> dict:
    """Eylemi uygular, YENİ durumu döndürür (ValueError = geçersiz hamle)."""
    s = {**state, "opened": list(state["opened"]), "offered": list(state["offered"]), "results": list(state["results"])}
    boxes = _boxes(pool, s)
    plan = _plan(s)
    ph = s["phase"]
    if ph == "pick" and action == "pick":
        if box is None or not 0 <= box < len(boxes):
            raise ValueError("Pick one of the boxes")
        s["mine"], s["phase"], s["left"] = box, "open", plan[0]
    elif ph == "open" and action == "open":
        if box is None or not 0 <= box < len(boxes) or box == s["mine"] or box in s["opened"]:
            raise ValueError("Open one of the closed boxes")
        s["opened"].append(box)
        s["left"] -= 1
        if s["left"] == 0:
            off = banker_offer(pool, s["key"], s["stage"], boxes, _remaining(pool, s, boxes), s["round"], len(plan), set(s["offered"]), _pos(s))
            s["offer"] = off
            s["offered"].append(off["idx"])
            s["phase"] = "offer"
    elif ph == "offer" and action == "deal":
        _finish(pool, s, boxes, s["offer"]["idx"], "deal")
    elif ph == "offer" and action == "dunk":
        s["offer"] = None
        if s["round"] == len(plan) - 1:
            s["phase"] = "final"
        else:
            s["round"] += 1
            s["phase"], s["left"] = "open", plan[s["round"]]
    elif ph == "stage_done" and action == "next":
        s.update({"stage": s["stage"] + 1, "phase": "pick", "mine": None, "opened": [], "round": 0, "left": 0, "offer": None})
    elif ph == "final" and action in ("swap", "keep"):
        other = next(b for b in range(len(boxes)) if b != s["mine"] and b not in s["opened"])
        _finish(pool, s, boxes, boxes[other] if action == "swap" else boxes[s["mine"]], action)
    else:
        raise ValueError(f"'{action}' is not allowed right now")
    return s


def _finish(pool, s, boxes, pool_idx, route):
    s["results"].append({"stage": s["stage"], "idx": int(pool_idx), "value": int(pool.at[pool_idx, "value"]), "route": route,
                         "round": s["round"] + 1})
    s["phase"] = "done" if (s["v"] == "classic" or s["stage"] == len(LINEUP_POS) - 1) else "stage_done"
    s["offer"] = None


def is_done(state: dict) -> bool:
    return state["phase"] == "done"


def lineup_rows(pool: pd.DataFrame, state: dict) -> list[dict]:
    return [pool.iloc[r["idx"]].to_dict() for r in state["results"]]


def lineup_par(pool: pd.DataFrame, state: dict) -> float:
    """Par: bu oyun kutularından (aşama başına bir) 300 rastgele lineup'ın lineup-uyum skoru medyanı (×100)."""
    from score_compat import _lineup_role_score
    per = [[pool.iloc[i].to_dict() for i in stage_boxes(pool, state["key"], st, "lineup")] for st in range(len(LINEUP_POS))]
    r = rng(GAME, "par", state["key"])
    vals = [float(_lineup_role_score([r.choice(p) for p in per])["lineup_score"]) for _ in range(PAR_SAMPLES)]
    return round(100 * float(np.median(vals)), 1)


def lineup_score(pool: pd.DataFrame, state: dict) -> float:
    from score_compat import _lineup_role_score
    return round(100 * float(_lineup_role_score(lineup_rows(pool, state))["lineup_score"]), 1)


def score(pool: pd.DataFrame, state: dict) -> float:
    """Classic: elinde kalan oyuncunun değeri. Lineup: 5 oyuncunun lineup-uyum skoru (×100) — toplam değer DEĞİL."""
    if state["v"] == "lineup":
        return lineup_score(pool, state)
    return int(state["results"][0]["value"])


def best_box_value(pool: pd.DataFrame, state: dict) -> int:
    return int(max(pool.at[i, "value"] for i in _boxes(pool, state)))


def _end_card(pool, res) -> dict:
    return {**card(pool, res["idx"], True), "value": res["value"], "route": res["route"], "round": res["round"]}


def view(pool: pd.DataFrame, state: dict) -> dict:
    """İstemciye giden görünüm: kapalı kutuların değeri YOK. Aşama/oyun bitince o aşamanın tahtası açılır."""
    boxes = _boxes(pool, state)
    reveal = state["phase"] in ("done", "stage_done")
    out_boxes = []
    for b, idx in enumerate(boxes):
        st = "mine" if b == state["mine"] else "opened" if b in state["opened"] else "closed"
        item = {"i": b, **card(pool, idx, st == "opened" or reveal), "state": st}
        if st == "opened" or reveal:
            item["value"] = int(pool.at[idx, "value"])
        out_boxes.append(item)
    plan = _plan(state)
    lineup = state["v"] == "lineup"
    v = {"variant": state["v"], "phase": state["phase"], "round": state["round"] + 1, "rounds": len(plan), "left": state["left"],
         "stage": state["stage"] + 1, "stages": len(LINEUP_POS) if lineup else 1, "position": _pos(state),
         "boxes": out_boxes, "offer": None, "result": None, "stage_result": None,
         "so_far": [_end_card(pool, r) for r in state["results"]] if lineup else []}
    if state["offer"]:
        o = state["offer"]
        v["offer"] = {**card(pool, o["idx"], True), "value": o["value"], "coef": round(coef(state["round"], len(plan)), 2)}
    if reveal and state["results"]:
        last = _end_card(pool, state["results"][-1])
        v["stage_result"] = {**last, "best_box": best_box_value(pool, state)}
    if state["phase"] == "done":
        if lineup:
            v["result"] = {"score": score(pool, state), "par": lineup_par(pool, state), "players": v["so_far"],
                           "total_value": sum(r["value"] for r in v["so_far"])}
        else:
            v["result"] = {**v["stage_result"], "score": score(pool, state)}
    return v


def share_text(state: dict, pts, site_path: str, par: float | None = None) -> str:
    if state["v"] == "lineup":
        tail = f" · par {par}" if par is not None else ""
        return f"Deal or Dunk Lineup · {pts} lineup score{tail}\n{site_path}"
    res = state["results"][0]
    how = {"deal": f"took the deal in round {res['round']}", "swap": "swapped boxes at the end", "keep": "kept my box to the end"}[res["route"]]
    return f"Deal or Dunk · {how} · {pts} pts\n{site_path}"
