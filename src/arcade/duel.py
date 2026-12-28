# -*- coding: utf-8 -*-
"""Big Games Kart Düellosu — tek oyunculu backend (D1a): AI destesi, hazır desteler, bellek-içi maç deposu.

Hiçbir kart değeri burada yazılmaz: deste seçimi kartların kendi statülerinden (off/dfn/chem/overall_pct/scores) ve
`match.lineup_strength`'ten türer. Buradaki sabitler yalnız deste kurma sezgisidir (kural/ağırlık), değer değil.
Maç sunucu-otoriterdir: insan hamlesi `match.act`, sonra AI (`match_ai.bot_move`) sırası gelene / maç bitene kadar oynar.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from itertools import combinations
from typing import Callable, Optional

from src.arcade import match as M
from src.arcade import match_ai as AI
from src.arcade.common import rng
from src.arcade.teams import team_identity

LEVELS = AI.LEVELS
GROUPS = ("carrier", "finisher", "defense", "system")
ALPHAS = {"medium": (0.0, 0.3, 0.6, 0.9), "hard": (0.0, 0.15, 0.3, 0.45, 0.6, 0.8, 1.0)}   # değer/maaş^alfa açgözlü deneme yelpazesi
HARD_NOISE_TRIES = 6
MAX_MATCHES = 500
IDLE_SECONDS = 30 * 60
CREATE_BURST, CREATE_WINDOW = 20, 600.0      # anahtar başına 10 dk'da en çok 20 maç
MOVE_BURST, MOVE_WINDOW = 90, 60.0           # anahtar başına dakikada en çok 90 hamle
MIN_SALARY_FLOOR = 1


class DuelError(Exception):
    """İstemciye gösterilebilir hata. `status` HTTP kodu."""

    def __init__(self, message: str, status: int = 400, ec: str | None = None, params: dict | None = None):
        super().__init__(message)
        self.status = status
        self.ec = ec                  # API hata kodu (api/error_codes.json)
        self.params = params or {}


# ── Deste kurma ──────────────────────────────────────────────────────────────

def card_value(c: dict) -> float:
    """Genel kart değeri (AI sezgisi): HÜC + SAV + yarım KİM + rozet gücü payı."""
    return c["off"] + c["dfn"] + 0.5 * c["chem"] + 0.1 * sum(b["power"] for b in c.get("badges", []))


def _greedy(pool: list, value: Callable[[dict], float], alpha: float, noise, cap: int, groups: bool) -> Optional[list]:
    """value/maaş^alfa sırasıyla; aynı oyuncu bir kez; kalan slotlara en ucuz kartlar rezerve; sınıf grubu önce tohumlanır."""
    mins = sorted(c["salary"] for c in pool)
    if len(mins) < M.DECK_SIZE:
        return None
    def score(c):
        v = value(c) / (max(c["salary"], MIN_SALARY_FLOOR) ** alpha)
        return v * (1.0 + noise.uniform(-0.12, 0.12)) if noise else v
    ranked = sorted(pool, key=lambda c: (-score(c), c["id"]))
    deck, pids, spent = [], set(), 0

    def fits(c):
        left = M.DECK_SIZE - len(deck) - 1
        floor = sum(sorted(x["salary"] for x in pool if x["player_id"] not in pids and x["player_id"] != c["player_id"])[:left])
        return c["player_id"] not in pids and spent + c["salary"] + floor <= cap

    def take(c):
        nonlocal spent
        deck.append(c); pids.add(c["player_id"]); spent += c["salary"]

    if groups:
        for g in GROUPS:
            if any(c["class_group"] == g for c in deck):
                continue
            for c in ranked:
                if c["class_group"] == g and fits(c):
                    take(c); break
    for c in ranked:
        if len(deck) == M.DECK_SIZE:
            break
        if c not in deck and fits(c):
            take(c)
    return deck if len(deck) == M.DECK_SIZE else None


def best_five_power(deck: list, k: int = 8) -> float:
    """Destenin en iyi beşlisinin (üst-k karttan) lineup_strength çarpanı × ortalama değer — AI deste seçimi ölçütü."""
    top = sorted(deck, key=lambda c: -card_value(c))[:k]
    best = 0.0
    for combo in combinations(top, M.LINEUP_SIZE):
        s = M.lineup_strength(list(combo))["mult"] * sum(card_value(c) for c in combo)
        best = max(best, s)
    return best


def best_five(deck: list, k: int = 8) -> list:
    """Destenin (üst-k karttan) en iyi beşlisi — `best_five_power` ile aynı ölçüt; deste kurucu önizlemesi için."""
    top = sorted(deck, key=lambda c: -card_value(c))[:k]
    if len(top) <= M.LINEUP_SIZE:
        return top
    return list(max(combinations(top, M.LINEUP_SIZE),
                    key=lambda combo: M.lineup_strength(list(combo))["mult"] * sum(card_value(c) for c in combo)))


def _random_valid(pool: list, r, cap: int) -> Optional[list]:
    order = pool[:]
    r.shuffle(order)
    deck, pids, spent = [], set(), 0
    for c in order:
        left = M.DECK_SIZE - len(deck) - 1
        rest = sorted(x["salary"] for x in pool if x["player_id"] not in pids and x["player_id"] != c["player_id"])[:left]
        if c["player_id"] in pids or spent + c["salary"] + sum(rest) > cap:
            continue
        deck.append(c); pids.add(c["player_id"]); spent += c["salary"]
        if len(deck) == M.DECK_SIZE:
            return deck
    return None


def ai_deck(pool: list, seed, level: str, cap: int = M.SALARY_CAP) -> list:
    """Havuzdan tavan altında 12 farklı oyunculu deste. easy rastgele; medium/hard değer/maaş açgözlü + sınıf çeşitliliği
    + en iyi beşli gücüyle seçim (hard daha çok deneme ve gürültü)."""
    if level not in LEVELS:
        raise DuelError("Unknown level", 400, "duel.level_invalid")
    r = rng("ai_deck", seed, level)
    if level == "easy":
        deck = _random_valid(pool, r, cap)
    else:
        cands = []
        for a in ALPHAS[level]:
            d = _greedy(pool, card_value, a, None, cap, True)
            if d: cands.append(d)
        if level == "hard":
            for _ in range(HARD_NOISE_TRIES):
                d = _greedy(pool, card_value, r.choice(ALPHAS["hard"]), r, cap, True)
                if d: cands.append(d)
        deck = max(cands, key=best_five_power) if cands else None
    if not deck:
        raise DuelError("Card pool too small for a deck", 409, "duel.pool_too_small")
    M.validate_deck(deck, cap)
    return deck


# ── Hazır desteler (stil başına havuzdan ÜRETİLİR) ────────────────────────────

def _sc(c, *keys) -> float:
    s = c.get("scores") or {}
    return sum(s.get(k, 0.0) for k in keys) / max(1, len(keys))


PRESET_STYLES = (
    ("pace-space", "Pace & Space", "Shooting and spacing everywhere.", lambda c: 100 * _sc(c, "Spacer", "Stretch", "Three-Level", "Gravity") + 0.3 * c["off"]),
    ("defense-first", "Defense First", "Win it on the other end.", lambda c: c["dfn"] + 60 * _sc(c, "Stopper", "Anchor")),
    ("star-power", "Star Power", "Top-heavy: the best players you can afford.", lambda c: 100 * c.get("overall_pct", 0.0)),
    ("chemistry", "Chemistry", "Roles that fit together.", lambda c: c["chem"] + 0.4 * (c["off"] + c["dfn"]) / 2),
    ("balanced", "Balanced", "A bit of everything.", card_value),
)


def preset_decks(pool: list, season: str, cap: int = M.SALARY_CAP) -> list:
    out = []
    for pid, name, blurb, fn in PRESET_STYLES:
        cands = [d for d in (_greedy(pool, fn, a, None, cap, pid in ("balanced", "chemistry")) for a in ((0.0, 0.15) if pid == "star-power" else (0.0, 0.3, 0.6, 0.9))) if d]
        if not cands:
            continue
        deck = max(cands, key=best_five_power)
        M.validate_deck(deck, cap)
        out.append({"id": pid, "name": name, "blurb": blurb, "team": team_identity(f"preset:{pid}:{season}"),
                    "card_ids": [c["id"] for c in deck], "cards": deck, "salary": sum(c["salary"] for c in deck)})
    return out


# ── Bellek-içi maç deposu ───────────────────────────────────────────────────

# Replay için kart anlık görüntüsü: motorun kullandığı alanlar (+ ad). Sezon dosyası güncellense bile kayıt aynı sonucu verir.
SNAPSHOT_FIELDS = ("id", "player_id", "name", "primary_arch", "class_group", "off", "dfn", "chem", "badges", "salary", "scores")


def snapshot(deck: list) -> list:
    return [{k: c[k] for k in SNAPSHOT_FIELDS if k in c} for c in deck]


def deck_sha(*decks) -> str:
    return hashlib.sha256(json.dumps(decks, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Store:
    """id → {state, level, user_id, created, last, decks, opponent, season, saved}. Saat enjekte edilebilir."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, max_matches: int = MAX_MATCHES):
        self.clock, self.max, self.m = clock, max_matches, {}
        self._hits: dict = {}

    def limited(self, key: str, kind: str) -> bool:
        burst, window = (CREATE_BURST, CREATE_WINDOW) if kind == "create" else (MOVE_BURST, MOVE_WINDOW)
        now = self.clock()
        q = [t for t in self._hits.get((key, kind), []) if now - t < window]
        if len(q) >= burst:
            self._hits[(key, kind)] = q
            return True
        q.append(now)
        self._hits[(key, kind)] = q
        return False

    def purge(self):
        now = self.clock()
        for k in [k for k, v in self.m.items() if now - v["last"] > IDLE_SECONDS]:
            del self.m[k]
        self._hits = {k: [t for t in v if now - t < CREATE_WINDOW] for k, v in self._hits.items()
                      if any(now - t < CREATE_WINDOW for t in v)}

    def create(self, deck: list, ai: list, level: str, user_id: Optional[int], season: str, seed: Optional[str] = None,
               opponent: Optional[dict] = None, ai_cap: Optional[int] = M.SALARY_CAP, extra: Optional[dict] = None) -> tuple:
        """opponent: hazır rakip kimliği (günlük/tarih modu); ai_cap=None → rakip destesi tavansız (gerçek kadro), insan destesi yine tavan altında."""
        self.purge()
        if len(self.m) >= self.max:
            raise DuelError("Too many active matches, try again soon", 503, "duel.server_busy")
        seed = seed or M.new_seed()
        opp = opponent or team_identity(f"opp:{seed}")
        if ai_cap is None:
            M.validate_deck(deck)
            M.validate_deck(ai, cap=10 ** 9)
        st = M.new_match(deck, ai, seed, names=("You", opp["name"]), validate=ai_cap is not None)
        mid = secrets.token_urlsafe(12)
        now = self.clock()
        self.m[mid] = {"state": st, "level": level, "user_id": user_id, "created": now, "last": now,
                       "decks": (deck, ai), "opponent": opp, "season": season, "saved": False, **(extra or {})}
        _ai_advance(st, level)
        return mid, self.m[mid]

    def get(self, mid: str, user_id: Optional[int]) -> dict:
        rec = self.m.get(mid)
        if rec is None:
            raise DuelError("Match not found", 404, "duel.match_not_found")
        if rec["user_id"] is not None and rec["user_id"] != user_id:
            raise DuelError("Match not found", 404, "duel.match_not_found")
        rec["last"] = self.clock()
        return rec

    def move(self, mid: str, user_id: Optional[int], move: dict) -> tuple:
        """İnsan hamlesi (side 0) + AI cevapları. (rec, new_log) döner; MatchError → DuelError(400)."""
        rec = self.get(mid, user_id)
        st = rec["state"]
        before = len(st["log"])
        try:
            M.act(st, 0, move)
        except M.MatchError as e:
            raise DuelError(str(e), 400, getattr(e, "ec", None), getattr(e, "params", None))
        _ai_advance(st, rec["level"])
        return rec, st["log"][before:]


def _ai_advance(state: dict, level: str) -> None:
    """AI (side 1) yapabileceği her hamleyi oynar: gizli beşli seçimi, eşleşme sırası. İnsanın sırası gelince durur."""
    guard = 0
    while state["phase"] != "done" and guard < 200:
        mv = AI.bot_move(state, 1, level)
        if mv is None:
            return
        M.act(state, 1, mv)
        guard += 1


def final_record(rec: dict) -> dict:
    """arcade_runs satırı: score = sayı farkı (insan − AI), detail = yeniden oynatılabilir kayıt."""
    st = rec["state"]
    deck, ai = rec["decks"]
    return {"score": st["score"][0] - st["score"][1],
            "detail": {"seed": st["seed"], "moves": st["moves"], "deck": [c["id"] for c in deck],
                       "ai_deck": [c["id"] for c in ai],
                       "deck_cards": snapshot(deck), "ai_deck_cards": snapshot(ai), "winner": st["winner"], "level": rec["level"],
                       "season": rec["season"], "deck_sha": deck_sha(deck, ai)}}
