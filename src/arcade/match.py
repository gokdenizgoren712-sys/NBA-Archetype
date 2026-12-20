# -*- coding: utf-8 -*-
"""Big Games maç motoru (G0b) — Kart Düellosu ve Roguelike'ın ortak, tohumlu, sunucu-otoriter simülasyonu.

Girdi: iki deste (src/arcade/cards.py kartları: off/dfn/chem 1–99, badges, scores, primary_arch, class_group, salary).
Akış (her çeyrek):  lineup (gizli beşli + taktik, eşzamanlı açılır) → matchup (sırayla savunma eşleşmesi;
Gravity kilitler) → resolve (possession blokları) → sonraki çeyrek. 4 çeyrek; eşitlikte uzatma (karar yok).

İlkeler
- Hiçbir kart değeri burada yazılmaz: kart statüleri persantilden, beşli gücü score_compat._lineup_role_score
  (5 pillar) + config.roles.AFFINITY_MATRIX'ten. Buradaki sabitler yalnız OYUN KURALI ağırlıklarıdır; değerleri
  `pytest -m balance` ölçer (docs/plans/big-games.md denge hedefleri).
- Deterministik: aynı (tohum, desteler, hamle kaydı) → aynı sonuç. Her çeyreğin RNG'si common.rng(seed, q, ...)
  ile ayrı türetilir; hamle zamanlaması sonucu değiştirmez. `replay()` hamle kaydından maçı yeniden kurar.
- Gizlilik: `view(state, side)` rakibin oynanmamış kartlarını ve açılmamış seçimini asla içermez; tohum maç
  bitince açılır.
- Durum düz dict (JSON'a yazılabilir) → oda verisi / arcade_runs kaydı olarak saklanabilir.
"""

from __future__ import annotations

import math
import secrets
from typing import Optional

from config.roles import AFFINITY_MATRIX
from src.arcade.common import rng as _rng
from src.score_compat import _lineup_role_score

# ── Oyun kuralları ────────────────────────────────────────────────────────────
DECK_SIZE = 12
LINEUP_SIZE = 5
QUARTERS = 4
SALARY_CAP = 110            # 12 kart; kart maaşı 4–30 (cards.SALARY_ANCHORS). G0c kalibrasyonu (bkz. plan)
POSS_PER_Q = 22             # taraf başına çeyrek possession'ı
OT_POSS = 8                 # uzatma possession'ı (karar yok, son beşliler)
MAX_OT = 3

FATIGUE_STEP = 0.10         # üst üste 2.+ çeyrek −%10 (birikimsiz; G0c 12-13: birikimli hali yıldızları aşırı cezalandırıyordu)
TACTICS = ("pace_space", "zone", "post_up", "switch")
# Döngü: her taktik bir sonrakini yener (pace_space > zone > post_up > switch > pace_space); karşıtlar nötr.
TACTIC_EDGE = 0.05          # kazanan taktik: o çeyrek hücum ×(1+edge)
FOUL_LIMIT = 2              # Pressure jetonu: 2 jeton → savunmacı bir sonraki çeyrek oturur

# Possession olasılığı: p = BASE + SLOPE·(saldırı − savunma), [P_MIN, P_MAX]
P_BASE, P_SLOPE, P_MIN, P_MAX = 0.47, 0.0045, 0.18, 0.80
LINEUP_W = 1.00             # beşli UYUMU (fit) çarpan ağırlığı — bkz. lineup_strength
FIT_CENTER = 0.19           # fit/uyum merkezleri: 2025-26 rastgele beşli medyanı (iki tarafa eşit kayar,
MULT_MIN, MULT_MAX = 0.65, 1.35  # beşli çarpanı sınırları
AFF_CENTER = 0.70           #  dengeyi değil yalnız mutlak skoru etkiler)
CHEM_W = 0.10               # ortalama KİM etkisi
DEF_W = 1.20                # savunma statüsünün eşleşmedeki ağırlığı (50 etrafında; >1 savunmayı güçlendirir)
AFF_W = 0.60                # beşli içi arketip uyumu etkisi (öncül matris)

CLASS_USAGE = {"carrier": 1.45, "system": 1.00, "finisher": 1.10, "defense": 0.70}
SYSTEM_AURA = 0.00          # Sistem sınıfı: takım arkadaşlarına HÜC ×(1 + aura·Ecosystem skoru)
FINISH_BONUS = 0.03         # Bitirici sınıfı: ikilik isabet +bonus·max(Finisher, Rim Runner, Force) skoru
SHOOT_KEYS = ("Spacer", "Three-Level", "Gravity", "3-and-D", "Stretch")

QUARTER_PHASES = ("lineup", "matchup")


class MatchError(Exception):
    """Kural ihlali (istemciye gösterilebilir). `ec`/`params`: API hata kodu (api/error_codes.json); davranışı etkilemez."""

    def __init__(self, message: str, ec: str | None = None, params: dict | None = None):
        super().__init__(message)
        self.ec = ec
        self.params = params or {}


# ── Yardımcılar ──────────────────────────────────────────────────────────────
def new_seed() -> str:
    return secrets.token_hex(8)


def _badge(card: dict, name: str) -> float:
    """Rozet gücü 0..1 (yoksa 0)."""
    for b in card.get("badges") or ():
        if b.get("name") == name:
            return max(0.0, min(1.0, float(b.get("power", 0)) / 99.0))
    return 0.0


def _score(card: dict, key: str) -> float:
    try:
        v = float((card.get("scores") or {}).get(key, 0.0))
        return 0.0 if math.isnan(v) else v
    except (TypeError, ValueError):
        return 0.0


def _row(card: dict) -> dict:
    r = {f"score_{k}": v for k, v in (card.get("scores") or {}).items()}
    r["primary_arch"] = card.get("primary_arch", "")
    return r


class _FastAffinity:
    """AFFINITY_MATRIX'in dict kopyası; get_affinity'nin beklediği index/columns/loc arayüzü (pandas .loc
    possession döngüsünde çok yavaş). Değerler matristen gelir, burada yazılmaz."""

    def __init__(self, m):
        self.index = set(m.index)
        self.columns = set(m.columns)
        self._d = {(a, b): float(m.loc[a, b]) for a in m.index for b in m.columns}
        self.loc = self

    def __getitem__(self, key):
        return self._d[key]


_AFF = _FastAffinity(AFFINITY_MATRIX)


def validate_deck(cards: list, cap: int = SALARY_CAP, size: int = DECK_SIZE) -> None:
    if len(cards) != size:
        raise MatchError(f"Deck must have {size} cards", "duel.deck_size", {"size": size})
    ids = [c["id"] for c in cards]
    if len(set(ids)) != len(ids):
        raise MatchError("Duplicate card", "duel.duplicate_card")
    pids = [c.get("player_id", c["id"]) for c in cards]
    if len(set(pids)) != len(pids):
        raise MatchError("Same player twice", "duel.duplicate_player")
    if sum(int(c.get("salary", 0)) for c in cards) > cap:
        raise MatchError("Deck is over the salary cap", "duel.deck_over_cap")


_POWER_CACHE: dict = {}
_POWER_CACHE_MAX = 50_000


def _power(cards: list) -> tuple:
    """(5-pillar gücü, beşli uyumu, pillar dökümü) — sıra-bağımsız, kart id'si + statüyle önbellekli
    (AI her çeyrek onlarca beşli dener)."""
    key = tuple(sorted((c["id"], c.get("off"), c.get("dfn")) for c in cards))
    hit = _POWER_CACHE.get(key)
    if hit is None:
        rs = _lineup_role_score([_row(c) for c in cards], affinity_matrix=_AFF)
        hit = (float(rs.get("lineup_score", 0.5)), float(rs.get("affinity", 0.65)), rs.get("pillar_breakdown", {}))
        if len(_POWER_CACHE) >= _POWER_CACHE_MAX:
            _POWER_CACHE.clear()
        _POWER_CACHE[key] = hit
    return hit


def _solo_power(card: dict) -> float:
    """Kartın tek başına beşli gücü (5 kopyası) — bireysel kalitenin 5-pillar karşılığı."""
    return _power([card] * LINEUP_SIZE)[0]


def lineup_strength(cards: list) -> dict:
    """Beşli bağlamı → hücum/savunma çarpanı.

    fit = beşlinin 5-pillar gücü − kartların tek başına güçlerinin ortalaması. Bireysel kalite zaten HÜC/SAV
    statüsünde; çarpan yalnız ROL TAMAMLAMAYI ödüllendirir (yoksa mutlak lineup_score yıldızları iki kez sayar ve
    uyumlu Rotasyon destesi Efsane destesine şans bulamaz — denge hedefi ≤%65). + KİM + arketip uyumu (öncül matris).
    """
    power, aff, pillars = _power(cards)
    fit = power - sum(_solo_power(c) for c in cards) / max(1, len(cards))
    chem = _lineup_chem(cards)
    mult = 1.0 + LINEUP_W * (fit - FIT_CENTER) + CHEM_W * (chem - 50) / 50 + AFF_W * (aff - AFF_CENTER)
    return {"power": round(power, 3), "fit": round(fit, 3), "affinity": round(aff, 3), "chem": round(chem, 1),
            "mult": round(max(MULT_MIN, min(MULT_MAX, mult)), 4),
            "pillars": pillars}


def pair_fit(cards: list, top: int = 3) -> list:
    """Beşlideki en uyumlu `top` ikili: [{a, b, affinity}] (öncül AFFINITY_MATRIX; ön yüz bağ çizgisi için, ≤3).
    Değer matristen gelir; ön yüz yüzde uydurmaz, affinity'yi gösterir."""
    out = []
    for i in range(len(cards)):
        for j in range(i + 1, len(cards)):
            a, b = cards[i], cards[j]
            out.append({"a": a["id"], "b": b["id"],
                        "affinity": round(_AFF._d.get((a.get("primary_arch"), b.get("primary_arch")), 0.65), 3)})
    out.sort(key=lambda x: -x["affinity"])
    return out[:top]


def _lineup_chem(cards: list) -> float:
    """Ortalama KİM; Playmaking rozeti sağ/sol komşuya +5·güç KİM verir (beşli sırası = saha sırası)."""
    chem = [float(c.get("chem", 50)) for c in cards]
    for i, c in enumerate(cards):
        pm = _badge(c, "Playmaking")
        if pm:
            for j in (i - 1, i + 1):
                if 0 <= j < len(chem):
                    chem[j] += 5 * pm
    return sum(chem) / max(1, len(chem))


# ── Durum ────────────────────────────────────────────────────────────────────
def new_match(deck_a: list, deck_b: list, seed: Optional[str] = None, *,
              cap: int = SALARY_CAP, validate: bool = True, names=("Home", "Away"),
              foul_limit: Optional[int] = FOUL_LIMIT) -> dict:
    """foul_limit=None → Pressure faul cezası kapalı (ör. Cap Space: aynı beşli 4 çeyrek oynar)."""
    if validate:
        validate_deck(deck_a, cap)
        validate_deck(deck_b, cap)
    return {
        "seed": seed or new_seed(),
        "quarter": 1,
        "phase": "lineup",
        "names": list(names),
        "sides": [_new_side(deck_a), _new_side(deck_b)],
        "pending": [None, None],        # gizli seçim: {"lineup": [ids], "tactic": str}
        "matchup": None,                # {"turn": side, "pairs": [[{att: def}], [{att: def}]], "locked": [...]}
        "quarters": [],                 # çeyrek sonuçları (herkese açık)
        "log": [],                      # possession olayları (herkese açık)
        "moves": [],                    # hamle kaydı (replay için)
        "score": [0, 0],
        "winner": None,
        "foul_limit": foul_limit,
    }


def _new_side(deck: list) -> dict:
    return {"deck": {c["id"]: c for c in deck}, "order": [c["id"] for c in deck],
            "lineup": [], "tactic": None, "streak": {}, "fouls": {}, "benched": [], "revealed": []}


def _card(state: dict, side: int, cid: str) -> dict:
    return state["sides"][side]["deck"][cid]


def available(state: dict, side: int) -> list:
    """Bu çeyrek sahaya sürülebilecek kart id'leri (faul cezalı olanlar hariç). Küçük kadroda (ör. Franchise 8 kart)
    cezalılar çıkınca 5'ten az kart kalırsa ceza o çeyrek uygulanmaz (beşli kurulamaz hale gelmesin)."""
    s = state["sides"][side]
    av = [cid for cid in s["order"] if cid not in s["benched"]]
    return av if len(av) >= LINEUP_SIZE else list(s["order"])


def fatigue_mult(state: dict, side: int, cid: str) -> float:
    n = state["sides"][side]["streak"].get(cid, 0)    # bu çeyrek dahil üst üste oynanan çeyrek
    return 1.0 - FATIGUE_STEP if n >= 2 else 1.0


# ── Hamleler ─────────────────────────────────────────────────────────────────
def act(state: dict, side: int, move: dict) -> dict:
    """Tek giriş noktası: move = {"type": "lineup", "lineup": [5 id], "tactic": str} | {"type": "assign",
    "defender": id, "attacker": id}. Durumu yerinde değiştirir ve döndürür."""
    if state["phase"] == "done":
        raise MatchError("Match is over", "duel.match_over")
    t = move.get("type")
    if t == "lineup":
        _submit_lineup(state, side, list(move.get("lineup") or []), move.get("tactic"))
    elif t == "assign":
        _assign(state, side, move.get("defender"), move.get("attacker"))
    else:
        raise MatchError("Unknown move", "duel.unknown_move")
    state["moves"].append([side, dict(move)])
    return state


def _submit_lineup(state, side, lineup, tactic):
    if state["phase"] != "lineup":
        raise MatchError("Not the lineup phase", "duel.not_lineup_phase")
    if state["pending"][side] is not None:
        raise MatchError("Lineup already submitted", "duel.lineup_submitted")
    if len(lineup) != LINEUP_SIZE or len(set(lineup)) != LINEUP_SIZE:
        raise MatchError(f"Pick {LINEUP_SIZE} different cards", "duel.pick_cards", {"count": LINEUP_SIZE})
    av = set(available(state, side))
    if any(cid not in av for cid in lineup):
        raise MatchError("Card not available", "duel.card_unavailable")
    if tactic not in TACTICS:
        raise MatchError("Pick a tactic", "duel.pick_tactic")
    state["pending"][side] = {"lineup": lineup, "tactic": tactic}
    if all(p is not None for p in state["pending"]):
        _reveal(state)


def _reveal(state):
    """İki seçim de geldi: aynı anda aç, yorgunluğu güncelle, Gravity kilitlerini kur, eşleşmeye geç."""
    for side in (0, 1):
        s = state["sides"][side]
        p = state["pending"][side]
        prev = set(s["lineup"])
        s["streak"] = {cid: (s["streak"].get(cid, 0) + 1 if cid in prev else 1) for cid in p["lineup"]}
        s["lineup"], s["tactic"] = p["lineup"], p["tactic"]
        for cid in p["lineup"]:
            if cid not in s["revealed"]:
                s["revealed"].append(cid)
    state["pending"] = [None, None]
    q = state["quarter"]
    # pairs[d] = savunan taraf d'nin atamaları: {rakip hücumcu id: kendi savunmacı id}
    m = {"turn": (q - 1) % 2, "pairs": [{}, {}], "locked": []}
    state["matchup"] = m
    for d in (0, 1):
        _apply_gravity(state, d)
    state["phase"] = "matchup"
    _advance_matchup(state)


def _apply_gravity(state, d):
    """Gravity: rakip hücumcu, savunan tarafın en iyi savunmacısını kendine çeker (eşleşme seçilemez)."""
    att_side = 1 - d
    m = state["matchup"]
    grav = sorted(((_badge(_card(state, att_side, a), "Gravity"), a) for a in state["sides"][att_side]["lineup"]),
                  reverse=True)
    for g, a in grav:
        if g <= 0:
            continue
        free = [x for x in state["sides"][d]["lineup"] if x not in m["pairs"][d].values()]
        if not free:
            break
        best = max(free, key=lambda x: (_card(state, d, x)["dfn"], x))
        m["pairs"][d][a] = best
        m["locked"].append([d, a])


def _open(state, d):
    """Savunan d için atanmamış (rakip hücumcu, kendi savunmacı) listeleri."""
    m = state["matchup"]
    atts = [a for a in state["sides"][1 - d]["lineup"] if a not in m["pairs"][d]]
    defs = [x for x in state["sides"][d]["lineup"] if x not in m["pairs"][d].values()]
    return atts, defs


def _advance_matchup(state):
    """Sırayı ilerlet; tek seçenek kalanları otomatik ata; ikisi de bitince çeyreği oyna."""
    m = state["matchup"]
    for d in (0, 1):
        atts, defs = _open(state, d)
        if len(atts) == 1:
            m["pairs"][d][atts[0]] = defs[0]
    left = [len(_open(state, d)[0]) for d in (0, 1)]
    if not any(left):
        _resolve_quarter(state)
        return
    if left[m["turn"]] == 0:
        m["turn"] = 1 - m["turn"]


def _assign(state, side, defender, attacker):
    if state["phase"] != "matchup":
        raise MatchError("Not the matchup phase", "duel.not_matchup_phase")
    m = state["matchup"]
    if m["turn"] != side:
        raise MatchError("Not your turn", "duel.not_your_turn")
    atts, defs = _open(state, side)
    if attacker not in atts or defender not in defs:
        raise MatchError("Invalid matchup", "duel.invalid_matchup")
    m["pairs"][side][attacker] = defender
    m["turn"] = 1 - side
    _advance_matchup(state)


def auto_assign(state, side) -> list:
    """Süre dolumu / AI orta: en iyi savunmacıyı en tehlikeli hücumcuya (sıra halinde)."""
    atts, defs = _open(state, side)
    atts = sorted(atts, key=lambda a: -_card(state, 1 - side, a)["off"])
    defs = sorted(defs, key=lambda x: -_card(state, side, x)["dfn"])
    return list(zip(defs, atts))


# ── Çözümleme ────────────────────────────────────────────────────────────────
def _tactic_edge(mine: str, theirs: str) -> float:
    i, j = TACTICS.index(mine), TACTICS.index(theirs)
    if (i + 1) % len(TACTICS) == j:
        return TACTIC_EDGE
    if (j + 1) % len(TACTICS) == i:
        return -TACTIC_EDGE
    return 0.0


def _ctx(state, side) -> dict:
    s = state["sides"][side]
    cards = [_card(state, side, cid) for cid in s["lineup"]]
    st = lineup_strength(cards)
    aura = {c["id"]: 1.0 + sum(SYSTEM_AURA * _score(o, "Ecosystem") for o in cards
                               if o is not c and o.get("class_group") == "system") for c in cards}
    return {"cards": cards, "strength": st, "aura": aura,
            "fat": {c["id"]: fatigue_mult(state, side, c["id"]) for c in cards}}


def _shoot_rate(card) -> float:
    return 0.22 + 0.33 * max(_score(card, k) for k in SHOOT_KEYS)


def _usage(card) -> float:
    """Şut payı ağırlığı: sınıf (taşıyıcı > bitirici > savunma) × HÜC."""
    return CLASS_USAGE.get(card.get("class_group"), 1.0) * (0.5 + card["off"] / 99)


def _possession(state, r, off_side, ox, dx, edge, out):
    """Tek possession. ox/dx: hücum/savunma bağlamı. Döner: sayı."""
    cards = ox["cards"]
    # Heliocentric: possession'ların ~%30–40'ı en güçlü taşıyıcıda
    helio = max(cards, key=lambda c: _badge(c, "Heliocentric"))
    hpw = _badge(helio, "Heliocentric")
    if hpw and r.random() < 0.30 + 0.10 * hpw:
        shooter = helio
    else:
        pool = [c for c in cards if not (hpw and c is helio)]
        ws = [_usage(c) for c in pool]
        shooter = r.choices(pool, weights=ws)[0]
    d_side = 1 - off_side
    def_id = state["matchup"]["pairs"][d_side].get(shooter["id"])
    defender = _card(state, d_side, def_id) if def_id else max(dx["cards"], key=lambda c: c["dfn"])

    att = shooter["off"] * ox["fat"][shooter["id"]] * ox["aura"][shooter["id"]] * ox["strength"]["mult"] * (1 + edge)
    if hpw:
        att *= (1 + 0.30 * hpw) if shooter is helio else (1 - 0.10 * hpw)
    dfn = defender["dfn"] * dx["fat"][defender["id"]] * dx["strength"]["mult"]
    dfn *= 1 + 0.05 * _badge(defender, "3-and-D")
    dfn = 50 + DEF_W * (dfn - 50)
    diff = att - dfn
    if diff < 0:
        diff *= 1 - 0.5 * _badge(shooter, "Shotmaker")
    p = max(P_MIN, min(P_MAX, P_BASE + P_SLOPE * diff))
    three = r.random() < _shoot_rate(shooter) + 0.04 * _badge(shooter, "3-and-D")
    if not three and shooter.get("class_group") == "finisher":
        p += FINISH_BONUS * max(_score(shooter, k) for k in ("Finisher", "Rim Runner", "Force"))
    made = r.random() < (p - 0.06 if three else p)
    pts = (3 if three else 2) if made else 0

    pr = _badge(shooter, "Pressure")
    if pr and r.random() < 0.12 * pr:
        f = state["sides"][d_side]["fouls"]
        f[defender["id"]] = f.get(defender["id"], 0) + 1

    passer = None
    if made and r.random() < 0.6:
        mates = [c for c in cards if c is not shooter]
        passer = r.choices(mates, weights=[CLASS_USAGE.get(c.get("class_group"), 1.0) + 2 * _score(c, "Playmaking")
                                           for c in mates])[0]
    out.append({"q": state["quarter"], "side": off_side, "shooter": shooter["id"], "defender": defender["id"],
                "passer": passer["id"] if passer else None, "pts": pts, "three": three})
    return pts


def _play(state, n_poss, tag) -> list:
    """İki taraf n_poss possession oynar (dönüşümlü). Döner: [sayı_a, sayı_b]."""
    q = state["quarter"]
    r = _rng(state["seed"], q, tag)
    cx = [_ctx(state, 0), _ctx(state, 1)]
    t = [state["sides"][0]["tactic"], state["sides"][1]["tactic"]]
    edge = [_tactic_edge(t[0], t[1]), _tactic_edge(t[1], t[0])]
    extra = 2 if "pace_space" in t else 0
    pts = [0, 0]
    ev: list = []
    first = (q - 1) % 2
    for i in range(n_poss + extra):
        for o in (first, 1 - first):
            pts[o] += _possession(state, r, o, cx[o], cx[1 - o], edge[o], ev)
    state["log"].extend(ev)
    return pts, cx


def _resolve_quarter(state):
    q = state["quarter"]
    pts, cx = _play(state, POSS_PER_Q, "q")
    state["score"][0] += pts[0]
    state["score"][1] += pts[1]
    mvp = _quarter_mvp(state, q)
    state["quarters"].append({"q": q, "pts": pts, "tactics": [state["sides"][i]["tactic"] for i in (0, 1)],
                              "lineups": [list(state["sides"][i]["lineup"]) for i in (0, 1)],
                              "pairs": [dict(state["matchup"]["pairs"][i]) for i in (0, 1)],
                              "strength": [cx[i]["strength"] for i in (0, 1)], "mvp": mvp})
    # faul cezası: limit dolanlar bir sonraki çeyrek oturur
    lim = state.get("foul_limit", FOUL_LIMIT)
    for s in state["sides"]:
        s["benched"] = [cid for cid, n in s["fouls"].items() if lim and n >= lim]
        for cid in s["benched"]:
            s["fouls"][cid] = 0
    if q >= QUARTERS:
        ot = 0
        while state["score"][0] == state["score"][1] and ot < MAX_OT:
            ot += 1
            state["quarter"] = QUARTERS + ot
            p, _ = _play(state, OT_POSS, "ot")
            state["score"][0] += p[0]
            state["score"][1] += p[1]
            state["quarters"].append({"q": QUARTERS + ot, "pts": p, "ot": True})
        if state["score"][0] == state["score"][1]:      # son çare: tohumlu yazı-tura
            state["winner"] = _rng(state["seed"], "tiebreak").randrange(2)
        else:
            state["winner"] = 0 if state["score"][0] > state["score"][1] else 1
        state["phase"] = "done"
        state["matchup"] = None
        return
    state["quarter"] = q + 1
    state["phase"] = "lineup"
    state["matchup"] = None


def _quarter_mvp(state, q) -> Optional[dict]:
    tot: dict = {}
    for e in state["log"]:
        if e["q"] == q:
            k = (e["side"], e["shooter"])
            tot[k] = tot.get(k, 0) + e["pts"]
            if e["passer"]:
                k2 = (e["side"], e["passer"])
                tot[k2] = tot.get(k2, 0) + 1
    if not tot:
        return None
    (side, cid), v = max(tot.items(), key=lambda kv: (kv[1], kv[0][1]))
    return {"side": side, "card": cid, "value": v}


def match_mvp(state) -> Optional[dict]:
    tot: dict = {}
    for e in state["log"]:
        tot[(e["side"], e["shooter"])] = tot.get((e["side"], e["shooter"]), 0) + e["pts"]
        if e["passer"]:
            tot[(e["side"], e["passer"])] = tot.get((e["side"], e["passer"]), 0) + 1
    if not tot:
        return None
    (side, cid), v = max(tot.items(), key=lambda kv: (kv[1], kv[0][1]))
    return {"side": side, "card": cid, "value": v}


# ── Görünüm (gizlilik) ───────────────────────────────────────────────────────
def view(state: dict, side: int) -> dict:
    """Taraf `side` için güvenli görünüm: kendi destesi tam; rakipten yalnız açılmış kartlar; açılmamış seçim yok."""
    me, opp = state["sides"][side], state["sides"][1 - side]
    m = state["matchup"]
    out = {
        "phase": state["phase"], "quarter": state["quarter"], "score": list(state["score"]),
        "you": side, "names": state["names"],
        "deck": [me["deck"][cid] for cid in me["order"]],
        "available": available(state, side),
        "fatigue": {cid: round(fatigue_mult(state, side, cid) * (1 - FATIGUE_STEP)
                               if cid in me["lineup"] else 1.0, 3) for cid in me["order"]},
        # fatigue = bu kart BİR SONRAKİ çeyrek de oynarsa çarpanı; fatigue_now = sahadaki beşlinin şu anki çarpanı
        "fatigue_now": {cid: round(fatigue_mult(state, side, cid), 3) for cid in me["lineup"]},
        "pair_fit": pair_fit([me["deck"][cid] for cid in me["lineup"]]),
        "fouls": dict(me["fouls"]), "benched": list(me["benched"]),
        "lineup": list(me["lineup"]), "tactic": me["tactic"],
        "submitted": state["pending"][side] is not None,
        "opp_submitted": state["pending"][1 - side] is not None,
        "opp_revealed": [opp["deck"][cid] for cid in opp["revealed"]],
        "opp_lineup": list(opp["lineup"]) if state["phase"] != "lineup" or state["quarters"] else [],
        "opp_tactic": opp["tactic"],
        "opp_deck_size": len(opp["order"]),
        "opp_benched": list(opp["benched"]),
        "quarters": state["quarters"], "log": state["log"][-80:],
        "winner": state["winner"],
    }
    if state["pending"][side] is not None:
        out["pending"] = state["pending"][side]
    if m:
        out["matchup"] = {"turn": m["turn"], "your_turn": m["turn"] == side,
                          "pairs": [dict(m["pairs"][0]), dict(m["pairs"][1])], "locked": m["locked"]}
    if state["phase"] == "done":
        out["seed"] = state["seed"]
        out["mvp"] = match_mvp(state)
    return out


# ── Yeniden oynatma (hile önleme / günlük skor doğrulama) ───────────────────
def replay(deck_a: list, deck_b: list, seed: str, moves: list, **kw) -> dict:
    st = new_match(deck_a, deck_b, seed, **kw)
    for side, mv in moves:
        act(st, side, mv)
    return st
