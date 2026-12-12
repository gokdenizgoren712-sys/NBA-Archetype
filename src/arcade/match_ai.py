# -*- coding: utf-8 -*-
"""Big Games AI (G0b) — maç motoru (src/arcade/match.py) için 3 zorluk.

easy   : rastgele beşli/taktik/eşleşme.
medium : açgözlü — yorgunluk-farkında en güçlü beşli (lineup_strength), en iyi savunmacı en tehlikeli hücumcuya,
         rakibin son taktiğine karşı taktik.
hard   : Monte Carlo — aday beşli × taktik kombinasyonlarını toplam MC_SIMS kez simüle eder (rakip modeli yalnız
         AÇILMIŞ rakip kartlarından; AI gizli bilgi görmez), eşleşmede kalan atamaların tam aramasını yapar.

AI simülasyonu kendi türetilmiş tohumuyla oynar — gerçek maç RNG'sini göremez.
Süre dolumu / bağlantı kopmasında sürücüler `bot_move(state, side, "medium")` çağırır.
"""

from __future__ import annotations

import copy
from itertools import combinations, permutations
from typing import Optional

from src.arcade import match as M
from src.arcade.common import rng as _rng

LEVELS = ("easy", "medium", "hard")
MC_SIMS = 200
CANDIDATE_POOL = 8          # açgözlü aramada değerlendirilen en iyi kart sayısı (C(8,5)=56 beşli)
HARD_CANDIDATES = 5         # MC'ye giren en iyi beşli sayısı


def _value(state, side, cid) -> float:
    """Kartın bu çeyrek oynarsa beklenen değeri (yorgunluk dahil)."""
    c = M._card(state, side, cid)
    s = state["sides"][side]
    streak = (s["streak"].get(cid, 0) + 1) if cid in s["lineup"] else 1
    fat = (1.0 - M.FATIGUE_STEP) ** max(0, streak - 1)
    return (0.55 * c["off"] + 0.45 * c["dfn"]) * fat


def _ranked_lineups(state, side, k_pool=CANDIDATE_POOL) -> list:
    av = M.available(state, side)
    pool = sorted(av, key=lambda cid: -_value(state, side, cid))[:k_pool]
    out = []
    for combo in combinations(pool, M.LINEUP_SIZE):
        cards = [M._card(state, side, cid) for cid in combo]
        mult = M.lineup_strength(cards)["mult"]
        out.append((sum(_value(state, side, cid) for cid in combo) / M.LINEUP_SIZE * mult, list(combo)))
    out.sort(key=lambda x: -x[0])
    return out


def _counter(tactic: Optional[str], r) -> str:
    if tactic not in M.TACTICS:
        return r.choice(M.TACTICS)
    i = M.TACTICS.index(tactic)
    return M.TACTICS[(i - 1) % len(M.TACTICS)]      # TACTICS[i-1] → TACTICS[i]'yi yener


def choose_lineup(state, side, level="medium") -> dict:
    r = _rng(state["seed"], "ai", side, state["quarter"], level)
    av = M.available(state, side)
    opp_last = state["sides"][1 - side]["tactic"]
    if level == "easy":
        return {"type": "lineup", "lineup": r.sample(av, M.LINEUP_SIZE), "tactic": r.choice(M.TACTICS)}
    ranked = _ranked_lineups(state, side)
    if level == "medium":
        return {"type": "lineup", "lineup": ranked[0][1], "tactic": _counter(opp_last, r)}
    return _mc_lineup(state, side, ranked[:HARD_CANDIDATES], r)


def _opp_model(state, side) -> list:
    """Rakip beşli tahmini: son beşlisi; yoksa açılmış kartlarından açgözlü; hiç yoksa kendi destemizin aynası."""
    o = 1 - side
    s = state["sides"][o]
    av = [cid for cid in M.available(state, o)]
    if s["lineup"] and all(cid in av for cid in s["lineup"]):
        return list(s["lineup"])
    known = [cid for cid in s["revealed"] if cid in av]
    if len(known) >= M.LINEUP_SIZE:
        return sorted(known, key=lambda cid: -_value(state, o, cid))[:M.LINEUP_SIZE]
    return None


def _mc_lineup(state, side, candidates, r) -> dict:
    opp_l = _opp_model(state, side)
    opp_t = state["sides"][1 - side]["tactic"]
    tactics = list(M.TACTICS)
    combos = [(lu, t) for _, lu in candidates for t in tactics]
    per = max(1, MC_SIMS // len(combos))
    best, best_v = None, None
    for lu, t in combos:
        tot = 0.0
        for i in range(per):
            sim = _sim_state(state, side, lu, t, opp_l, opp_t or r.choice(tactics), f"mc{i}")
            if sim is None:
                return {"type": "lineup", "lineup": candidates[0][1], "tactic": _counter(opp_t, r)}
            tot += sim
        v = tot / per
        if best_v is None or v > best_v:
            best, best_v = (lu, t), v
    return {"type": "lineup", "lineup": best[0], "tactic": best[1]}


def _sim_state(state, side, lineup, tactic, opp_lineup, opp_tactic, tag) -> Optional[float]:
    """Hafif kopya üzerinde bir çeyrek oynat; side açısından sayı farkı. Rakip modeli yoksa None."""
    if opp_lineup is None:
        return None
    st = {k: v for k, v in state.items() if k not in ("log", "moves", "quarters")}
    st = copy.deepcopy(st)
    st.update(log=[], moves=[], quarters=[], seed=f"{state['seed']}|{tag}|ai", pending=[None, None])
    for sd, lu, t in ((side, lineup, tactic), (1 - side, opp_lineup, opp_tactic)):
        s = st["sides"][sd]
        prev = set(s["lineup"])
        s["streak"] = {cid: (s["streak"].get(cid, 0) + 1 if cid in prev else 1) for cid in lu}
        s["lineup"], s["tactic"] = list(lu), t
    st["matchup"] = {"turn": 0, "pairs": [{}, {}], "locked": []}
    for d in (0, 1):
        M._apply_gravity(st, d)
        for de, at in M.auto_assign(st, d):
            st["matchup"]["pairs"][d][at] = de
    pts, _ = M._play(st, M.POSS_PER_Q, "q")
    return pts[side] - pts[1 - side]


def choose_assign(state, side, level="medium") -> dict:
    atts, defs = M._open(state, side)
    r = _rng(state["seed"], "ai-as", side, state["quarter"], len(atts), level)
    if level == "easy":
        return {"type": "assign", "defender": r.choice(defs), "attacker": r.choice(atts)}
    if level == "medium" or len(atts) > 5:
        d, a = M.auto_assign(state, side)[0]
        return {"type": "assign", "defender": d, "attacker": a}
    # hard: kalan atamaların tam araması — beklenen açığı (usage-ağırlıklı HÜC−SAV) en aza indir
    best, best_v = None, None
    for perm in permutations(defs, len(atts)):
        v = 0.0
        for de, at in zip(perm, atts):
            ac, dc = M._card(state, 1 - side, at), M._card(state, side, de)
            v += M._usage(ac) * max(0.0, ac["off"] - dc["dfn"] * (1 + 0.05 * M._badge(dc, "3-and-D")))
        if best_v is None or v < best_v:
            best, best_v = list(zip(perm, atts)), v
    # en tehlikeli hücumcunun ataması önce
    best.sort(key=lambda p: -M._card(state, 1 - side, p[1])["off"])
    return {"type": "assign", "defender": best[0][0], "attacker": best[0][1]}


def bot_move(state, side, level="medium") -> Optional[dict]:
    """Bu tarafın şu an yapması gereken hamle (yoksa None)."""
    if state["phase"] == "lineup" and state["pending"][side] is None:
        return choose_lineup(state, side, level)
    if state["phase"] == "matchup" and state["matchup"]["turn"] == side and M._open(state, side)[0]:
        return choose_assign(state, side, level)
    return None


def play_bots(deck_a, deck_b, seed, levels=("medium", "medium"), **kw) -> dict:
    """İki bot tam maç oynar (denge testi / AI-vs-AI)."""
    st = M.new_match(deck_a, deck_b, seed, **kw)
    guard = 0
    while st["phase"] != "done":
        moved = False
        for side in (0, 1):
            mv = bot_move(st, side, levels[side])
            if mv:
                M.act(st, side, mv)
                moved = True
                if st["phase"] == "done":
                    break
        guard += 1
        if not moved or guard > 500:
            raise RuntimeError("bot loop stalled")
    return st
