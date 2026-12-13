# -*- coding: utf-8 -*-
"""Big Games denge ölçümü (G0c): deste üreticileri + bot maç koşucusu. `tests/test_bigg_balance.py` ve
`scripts/bigg_tune.py` AYNI fonksiyonları kullanır (planlayıcının scratch betiğiyle aynı tanımlar).

Metrikler:
  • sınıf-ağır deste (hedef sınıftan 6 kart; system: 2) vs rastgele deste (aynı maaş bandı) — sınıf başına kazanma oranı
  • Efsane-ağırlıklı (sinerji-kör) vs uyumlu Rotasyon destesi — Efsane tarafının kazanma oranı
  • dönem başına ortalama statü ((HÜC+SAV+KİM)/3) farkı
Orta AI her iki tarafta. Tavan her çağrıda `match.SALARY_CAP`'ten okunur (tune aracı değiştirebilsin).
"""

from __future__ import annotations

import math
from itertools import combinations

from src.arcade import match as M
from src.arcade import match_ai as AI
from src.arcade.common import rng

GROUPS = ("carrier", "finisher", "defense", "system")
TARGET_COUNT = {"carrier": 6, "finisher": 6, "defense": 6, "system": 2}
BAND = 10                 # maaş bandı: [tavan−10, tavan]
MIN_SALARY = 4            # kart maaşı tabanı (cards.SALARY_ANCHORS ilk çapa)
CLIMB_STEPS = 600
LEGEND_PICKS = 3


def _min_left(pool, used_pids, left):
    return sum(sorted(c["salary"] for c in pool if c["player_id"] not in used_pids)[:left])


def random_deck(pool, r, cap=None, band=BAND, force=None, tries=400):
    """Rastgele 12 kart, farklı oyuncu, maaş [cap−band, cap]. `force` = [(grup, adet)] ön-seçim."""
    cap = M.SALARY_CAP if cap is None else cap
    lo = cap - band
    best, best_gap = None, 10 ** 9
    by_group = {g: [c for c in pool if c["class_group"] == g] for g in GROUPS}
    for _ in range(tries):
        deck, pids = [], set()
        for g, n in (force or []):
            for c in r.sample(by_group[g], min(n, len(by_group[g]))):
                if c["player_id"] not in pids:
                    deck.append(c); pids.add(c["player_id"])
        rest = pool[:]
        r.shuffle(rest)
        for c in rest:
            if len(deck) == M.DECK_SIZE:
                break
            if c["player_id"] not in pids:
                deck.append(c); pids.add(c["player_id"])
        s = sum(c["salary"] for c in deck)
        if lo <= s <= cap:
            return deck
        gap = lo - s if s < lo else s - cap
        if gap < best_gap and s <= cap:
            best, best_gap = deck, gap
    if best is None:   # hiç tavan altı örnek bulunamadıysa en ucuz tamamlama
        best = sorted(pool, key=lambda c: c["salary"])[:M.DECK_SIZE]
    return best


def class_heavy_deck(pool, group, r, cap=None):
    return random_deck(pool, r, cap, force=[(group, TARGET_COUNT[group])])


def legend_deck(pool, r, cap=None):
    """3 legend/star (toplam ≤ tavan−9·MIN) + tavana sığan en yüksek HÜC+SAV kartlar (sinerji-kör)."""
    cap = M.SALARY_CAP if cap is None else cap
    stars = [c for c in pool if c["rarity"] in ("legend", "star")]
    for _ in range(200):
        pick = r.sample(stars, LEGEND_PICKS)
        if len({c["player_id"] for c in pick}) == LEGEND_PICKS and sum(c["salary"] for c in pick) <= cap - 9 * MIN_SALARY:
            break
    else:
        pick = sorted(stars, key=lambda c: c["salary"])[:LEGEND_PICKS]
    return _fill(pool, pick, cap, key=lambda c: c["off"] + c["dfn"], size=M.DECK_SIZE)


def _fill(pool, deck, cap, key, size, allowed=None):
    deck = list(deck); pids = {c["player_id"] for c in deck}
    spent = sum(c["salary"] for c in deck)
    for c in sorted(pool, key=lambda c: (-key(c), c["id"])):
        if len(deck) == size:
            break
        if allowed is not None and not allowed(c):
            continue
        if c["player_id"] in pids:
            continue
        left = size - len(deck) - 1
        floor = sum(sorted(x["salary"] for x in pool if x["player_id"] not in pids and x["player_id"] != c["player_id"]
                           and (allowed is None or allowed(x)))[:left])
        if spent + c["salary"] + floor <= cap:
            deck.append(c); pids.add(c["player_id"]); spent += c["salary"]
    return deck


def _lineup_value(cards):
    return M.lineup_strength(cards)["mult"] * math.sqrt(sum(c["off"] + c["dfn"] for c in cards) / 10)


def rotation_deck(pool, r, cap=None):
    """Yalnız rotation: 600 adım tepe tırmanma ile beşli (lineup_strength.mult × √(Σ(HÜC+SAV)/10)), sonra tavana
    sığan en iyi 7 yedek (HÜC+SAV+KİM)."""
    cap = M.SALARY_CAP if cap is None else cap
    rot = [c for c in pool if c["rarity"] == "rotation"]
    budget = cap - 7 * MIN_SALARY
    cur = None
    for _ in range(200):
        cur = r.sample(rot, M.LINEUP_SIZE)
        if sum(c["salary"] for c in cur) <= budget:
            break
    else:
        cur = sorted(rot, key=lambda c: c["salary"])[:M.LINEUP_SIZE]
    val = _lineup_value(cur)
    for _ in range(CLIMB_STEPS):
        i = r.randrange(M.LINEUP_SIZE)
        c = r.choice(rot)
        if c["player_id"] in {x["player_id"] for x in cur}:
            continue
        cand = cur[:i] + [c] + cur[i + 1:]
        if sum(x["salary"] for x in cand) > budget:
            continue
        v = _lineup_value(cand)
        if v > val:
            cur, val = cand, v
    return _fill(rot, cur, cap, key=lambda c: c["off"] + c["dfn"] + c["chem"], size=M.DECK_SIZE)


def play(deck_a, deck_b, seed):
    st = AI.play_bots(deck_a, deck_b, seed, levels=("medium", "medium"), cap=M.SALARY_CAP, validate=False)
    return st


def class_win_rates(pool, n_per_group, seed="bal", groups=GROUPS):
    """{grup: sınıf-ağır destenin kazanma oranı}; taraf sırası dönüşümlü."""
    out = {}
    for g in groups:
        r = rng("bal-class", seed, g)
        wins = 0
        for i in range(n_per_group):
            heavy = class_heavy_deck(pool, g, r)
            opp = random_deck(pool, r)
            if i % 2 == 0:
                wins += play(heavy, opp, f"{seed}:{g}:{i}")["winner"] == 0
            else:
                wins += play(opp, heavy, f"{seed}:{g}:{i}")["winner"] == 1
        out[g] = wins / n_per_group
    return out


def class_lean_rates(pool, n, seed="bal", with_counts=False):
    """ANA sınıf metriği (G0c kararı, 12-13): maaşı eşit rastgele destelerle n orta-AI maçı; her sınıf için
    "o sınıftan rakibinden DAHA ÇOK kart-çeyrek sahaya süren taraf kazandı mı" oranı. Sınıfa yaslanmanın tek başına
    avantaj/dezavantaj olmadığını ölçer. (Sınıf-ağır deste metriği `class_win_rates` ayrıca rol TEKRARI cezasını da
    ölçer — 6 taşıyıcılı deste 5-pillar Role Fit'e takılır; bu tasarım gereği, o yüzden yalnız geniş bantla izlenir.)"""
    r = rng("bal-lean", seed)
    w = {g: 0 for g in GROUPS}
    k = {g: 0 for g in GROUPS}
    for i in range(n):
        a, b = random_deck(pool, r), random_deck(pool, r)
        st = play(a, b, f"{seed}:lean:{i}")
        cnt = [{g: 0 for g in GROUPS}, {g: 0 for g in GROUPS}]
        for q in st["quarters"]:
            for side in (0, 1):
                for cid in q.get("lineups", [[], []])[side]:
                    cnt[side][st["sides"][side]["deck"][cid]["class_group"]] += 1
        for g in GROUPS:
            d = cnt[0][g] - cnt[1][g]
            if d:
                k[g] += 1
                w[g] += st["winner"] == (0 if d > 0 else 1)
    rates = {g: (w[g] / k[g] if k[g] else 0.5) for g in GROUPS}
    return (rates, k) if with_counts else rates


def legend_vs_rotation(pool, n, seed="bal", return_wins=False):
    """Efsane-ağırlıklı destenin uyumlu Rotasyon destesine karşı kazanma oranı."""
    r = rng("bal-lr", seed)
    rots = [rotation_deck(pool, r) for _ in range(max(6, min(30, n // 20)))]
    wins = 0
    for i in range(n):
        leg = legend_deck(pool, r)
        rot = rots[r.randrange(len(rots))]
        if i % 2 == 0:
            wins += play(leg, rot, f"{seed}:lr:{i}")["winner"] == 0
        else:
            wins += play(rot, leg, f"{seed}:lr:{i}")["winner"] == 1
    return wins if return_wins else wins / n


def era_means(cards_by_season):
    """{sezon: (HÜC+SAV+KİM)/3 ortalaması}."""
    return {s: sum(c["off"] + c["dfn"] + c["chem"] for c in cs) / (3 * len(cs)) for s, cs in cards_by_season.items() if cs}
