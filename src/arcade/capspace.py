# -*- coding: utf-8 -*-
"""Cap Space — günlük bütçe-beşli oyunu (çekirdek: tahta, bütçe, puanlama). Saf Python, ağ yok.

Kural (kullanıcı, 2026-12-13): 5 maaş bandından (bench/rotation/starter/star/superstar) her birinde 5 kart → 25 kartlık
günlük tahta. Oyuncu 25 karttan SERBEST 5 kart seçer, bütçeyi aşmadan. İkilem: yıldıza para basarsan kalanı ucuz kalır.

- Kartlar: src/arcade/cards.py (güncel sezon). Fiyat = kartın kendi `salary`'si (elle değer yok).
- Pozisyon: seçimde şart YOK (5-pillar beşli gücü yapısız beşliyi zaten cezalandırır); tahta her bantta en az bir
  guard (PG/SG) + bir big (PF/C) ve mümkünse bir wing (SF) içerir, bant içinde farklı primary_arch tercih edilir.
- Bütçe: bant medyan fiyatlarının toplamı × BUDGET_FRAC. Tahta ancak şu koşullarla kabul edilir (yoksa tohum ilerler):
  en ucuz 5 ≤ bütçe < en pahalı 5, VE en az iki farklı strateji ("yıldız + ucuzlar" / "dengeli") vekil puanda
  birbirine STRATEGY_TOL içinde → "hep en pahalıyı al" tek çözüm olamaz.
- Puan: G0b maç motoru (src/arcade/match.py) — seçilen beşli, günün sabit "ev sahibi" beşlisine karşı SIM_SEEDS sabit
  tohumla 4 çeyrek (aynı beşli, otomatik eşleşme, taktik yok) oynar; ortalama sayı farkı günün aday en iyi/en kötü
  beşlisine göre 0–100 min-max. Deterministik: aynı beşli = aynı puan; sunucu hesaplar.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations
from typing import Optional

from src.arcade import match as M
from src.arcade.common import rng as _rng

BANDS = (("bench", 4, 6), ("rotation", 7, 10), ("starter", 11, 15), ("star", 16, 22), ("superstar", 23, 30))
PER_BAND = 5
PICKS = 5
BUDGET_FRAC = 0.90          # bütçe = Σ bant medyan fiyatı × bu
STRATEGY_TOL = 4.0          # en az iki stratejinin en iyi simüle sayı farkı birbirine bu kadar yakın olmalı (sayı)
GREEDY_GAP = 1.0            # "bütçeyi en çok harcayan" beşli günün en iyisinden en az bu kadar geride olmalı
TOP_PER_STRATEGY = 3        # strateji başına simüle edilen en iyi vekil aday
SIM_SEEDS = 20
MAX_REROLL = 40
_GUARDS, _BIGS = ("PG", "SG"), ("PF", "C")


class CapSpaceError(Exception):
    pass


def band_of(card: dict) -> Optional[str]:
    s = int(card.get("salary", 0))
    for name, lo, hi in BANDS:
        if lo <= s <= hi:
            return name
    return None


def _proxy(cards: list) -> float:
    """Hızlı vekil güç: beşli çarpanı × ortalama (HÜC/SAV). Aday aramada ve strateji kontrolünde kullanılır."""
    st = M.lineup_strength(cards)["mult"]
    return st * sum(0.55 * c["off"] + 0.45 * c["dfn"] for c in cards) / len(cards)


def _strategy(cards: list) -> str:
    n_top = sum(1 for c in cards if band_of(c) in ("star", "superstar"))
    return "stars" if n_top >= 2 else ("one-star" if n_top == 1 else "balanced")


def _pick_band(r, pool: list, used: set) -> Optional[list]:
    """Banttan 5 kart: ≥1 guard, ≥1 big, mümkünse 1 wing; arketip tekrarından kaçın."""
    pool = [c for c in pool if c["player_id"] not in used]
    if len(pool) < PER_BAND:
        return None
    r.shuffle(pool)
    out: list = []

    def take(pred):
        for c in pool:
            if c not in out and pred(c) and c["primary_arch"] not in {x["primary_arch"] for x in out}:
                out.append(c)
                return True
        for c in pool:
            if c not in out and pred(c):
                out.append(c)
                return True
        return False

    if not take(lambda c: c["position"] in _GUARDS) or not take(lambda c: c["position"] in _BIGS):
        return None
    take(lambda c: c["position"] == "SF")
    while len(out) < PER_BAND and take(lambda c: True):
        pass
    return out if len(out) == PER_BAND else None


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _feasible(board: list, budget: int):
    for combo in combinations(board, PICKS):
        if sum(c["salary"] for c in combo) <= budget:
            yield combo


def _make_board(cards: list, day: str, attempt: int) -> Optional[dict]:
    r = _rng("capspace", day, attempt)
    by_band = {b[0]: [c for c in cards if band_of(c) == b[0]] for b in BANDS}
    used: set = set()
    board: list = []
    for name, _, _ in BANDS:
        picked = _pick_band(r, by_band[name], used)
        if picked is None:
            return None
        used |= {c["player_id"] for c in picked}
        board += picked
    medians = [_median([c["salary"] for c in board if band_of(c) == b[0]]) for b in BANDS]
    budget = int(round(sum(medians) * BUDGET_FRAC))
    prices = sorted(c["salary"] for c in board)
    if not (sum(prices[:PICKS]) <= budget < sum(prices[-PICKS:])):
        return None
    # ev sahibi beşlisi: tahta dışı, starter bandından guard/wing/big dengeli 5 kart
    house = _pick_band(r, [c for c in by_band["starter"] if c["player_id"] not in used], set())
    if house is None:
        return None
    # strateji çeşitliliği (gerçek simülasyonla): her stratejinin vekil puanca en iyi TOP_PER_STRATEGY adayı oynatılır
    feas = list(_feasible(board, budget))
    cand: dict = {}
    for combo in sorted(feas, key=lambda c: -_proxy(list(c))):
        lst = cand.setdefault(_strategy(combo), [])
        if len(lst) < TOP_PER_STRATEGY:
            lst.append(combo)
    best = {k: max(margin(list(c), house, day) for c in v) for k, v in cand.items()}
    top = max(best.values())
    if sum(1 for v in best.values() if v >= top - STRATEGY_TOL) < 2:
        return None
    greedy = max(feas, key=lambda c: (sum(x["salary"] for x in c), _proxy(list(c))))
    if margin(list(greedy), house, day) > top - GREEDY_GAP:
        return None
    return {"day": day, "attempt": attempt, "budget": budget, "board": board, "house": house,
            "strategies": {k: round(v, 1) for k, v in best.items()}}


def build_day(cards: list, day: str) -> dict:
    """Günün tahtası (tohumlu, deterministik). Uygun tahta bulunamazsa CapSpaceError."""
    for attempt in range(MAX_REROLL):
        b = _make_board(cards, day, attempt)
        if b:
            return b
    raise CapSpaceError("no valid board")


def _deck(cards: list) -> list:
    return [dict(c) for c in cards]


def margin(five: list, house: list, day: str) -> float:
    """Beşlinin ev sahibine karşı SIM_SEEDS tohumlu ortalama sayı farkı (aynı beşli 4 çeyrek, otomatik eşleşme)."""
    tot = 0.0
    lu_a, lu_b = [c["id"] for c in five], [c["id"] for c in house]
    for i in range(SIM_SEEDS):
        st = M.new_match(_deck(five), _deck(house), f"capspace|{day}|{i}", validate=False, foul_limit=None)
        while st["phase"] != "done":
            if st["phase"] == "lineup":
                M.act(st, 0, {"type": "lineup", "lineup": lu_a, "tactic": M.TACTICS[0]})
                M.act(st, 1, {"type": "lineup", "lineup": lu_b, "tactic": M.TACTICS[0]})
            else:
                side = st["matchup"]["turn"]
                d, a = M.auto_assign(st, side)[0]
                M.act(st, side, {"type": "assign", "defender": d, "attacker": a})
        tot += st["score"][0] - st["score"][1]
    return tot / SIM_SEEDS


def score_range(day_board: dict, k: int = 12) -> tuple:
    """Günün min-max referansı: vekil puana göre en iyi k ve en kötü k uygun beşliyi simüle et."""
    feas = sorted(_feasible(day_board["board"], day_board["budget"]), key=lambda c: _proxy(list(c)))
    cands = feas[:k] + feas[-k:]
    ms = [margin(list(c), day_board["house"], day_board["day"]) for c in cands]
    return min(ms), max(ms)


def validate_pick(day_board: dict, ids: list) -> list:
    if len(ids) != PICKS or len(set(ids)) != PICKS:
        raise CapSpaceError(f"Pick {PICKS} different cards")
    by_id = {c["id"]: c for c in day_board["board"]}
    if any(i not in by_id for i in ids):
        raise CapSpaceError("Card not on today's board")
    five = [by_id[i] for i in ids]
    if sum(c["salary"] for c in five) > day_board["budget"]:
        raise CapSpaceError("Over budget")
    return five


def score_pick(day_board: dict, ids: list, rng_range: Optional[tuple] = None) -> dict:
    """Gönderimi puanla → {score 0–100, margin, spent, budget, strength}. rng_range verilmezse hesaplanır (yavaş;
    çağıran gün başına önbelleklemeli)."""
    five = validate_pick(day_board, ids)
    lo, hi = rng_range or score_range(day_board)
    m = margin(five, day_board["house"], day_board["day"])
    score = 100.0 * (m - lo) / (hi - lo) if hi > lo else 50.0
    return {"score": int(round(max(0.0, min(100.0, score)))), "margin": round(m, 1),
            "spent": sum(c["salary"] for c in five), "budget": day_board["budget"],
            "strength": M.lineup_strength(five)}


@lru_cache(maxsize=4)
def cached_day(season: str, day: str) -> tuple:
    """(tahta, min-max) — gün başına bir kez hesaplanır. Kartlar cards.build_cards(season)."""
    from src.arcade.cards import build_cards
    b = build_day(build_cards(season), day)
    return b, score_range(b)
