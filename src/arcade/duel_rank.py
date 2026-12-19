# -*- coding: utf-8 -*-
"""Kart Düellosu dereceli (D3a): Elo matematiği, mevsim anahtarı, eşleştirme kuyruğu. Saf Python, saat enjekte edilebilir.

Elo: K=32, ilk 10 maçta K=48, beraberlik yok. Mevsim = takvim çeyreği ("2026Q4", Europe/Istanbul günü) → mevsimlik sıfırlama
(her mevsim anahtarı kendi satırı, başlangıç 1000). Kuyruk: ±100 içinde eşler; 30 sn bekleyen için ±250, 60 sn sonra herkes.
"""

from __future__ import annotations

from typing import Callable, Optional

from src.arcade.common import day_key

START_RATING = 1000
K_NORMAL, K_NEW, NEW_GAMES = 32, 48, 10
WINDOWS = ((30.0, 100), (60.0, 250))        # (bekleme < sn, rating penceresi); sonrası sınırsız
MATCH_KEEP_SECONDS = 180.0                  # eşleşme bilgisi bu kadar süre sorgulanabilir (yeniden bağlanma)


def season_key(day: Optional[str] = None) -> str:
    """Takvim çeyreği: '2026-12-14' → '2026Q4'."""
    d = day or day_key()
    return f"{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}"


def expected(ra: float, rb: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))


def k_for(games: int) -> int:
    return K_NEW if games < NEW_GAMES else K_NORMAL


def elo_update(ra: int, rb: int, a_won: bool, games_a: int, games_b: int) -> tuple:
    """(yeni_a, yeni_b). Her oyuncunun kendi K'si; beraberlik yok."""
    ea = expected(ra, rb)
    sa = 1.0 if a_won else 0.0
    return round(ra + k_for(games_a) * (sa - ea)), round(rb + k_for(games_b) * ((1.0 - sa) - (1.0 - ea)))


def window(waited: float) -> float:
    """Bekleme süresine göre kabul edilen rating farkı (sınırsız = inf)."""
    for until, w in WINDOWS:
        if waited < until:
            return float(w)
    return float("inf")


class Matchmaker:
    """Bellek-içi kuyruk. entries: user_id → {rating, since, name, deck, match}. Eşleşme: bekleyenleri en uzun bekleyenden başlayarak,
    en yakın rating'li uygun rakibe (fark ≤ iki tarafın penceresinden büyüğü)."""

    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.q: dict = {}

    def enqueue(self, uid: int, rating: int, name: str, deck: list) -> None:
        cur = self.q.get(uid)
        if cur and not cur.get("match"):                       # yeniden kuyruğa girmek bekleme süresini sıfırlamaz, desteyi günceller
            cur.update(rating=rating, name=name, deck=deck)
            return
        self.q[uid] = {"rating": rating, "since": self.clock(), "name": name, "deck": deck, "match": None, "matched_at": None}

    def cancel(self, uid: int) -> bool:
        e = self.q.get(uid)
        if e and not e["match"]:
            del self.q[uid]
            return True
        return False

    def find_pairs(self) -> list:
        """Eşleşebilen çiftler [(uid_a, uid_b)] (kuyruktan düşmez; çağıran `set_match` ile işaretler)."""
        now = self.clock()
        waiting = sorted((u for u, e in self.q.items() if not e["match"]), key=lambda u: self.q[u]["since"])
        used, pairs = set(), []
        for a in waiting:
            if a in used:
                continue
            ea = self.q[a]
            best, bd = None, None
            for b in waiting:
                if b == a or b in used:
                    continue
                eb = self.q[b]
                diff = abs(ea["rating"] - eb["rating"])
                if diff <= max(window(now - ea["since"]), window(now - eb["since"])) and (bd is None or diff < bd):
                    best, bd = b, diff
            if best is not None:
                used |= {a, best}
                pairs.append((a, best))
        return pairs

    def set_match(self, uid: int, info: dict) -> None:
        e = self.q.get(uid)
        if e:
            e["match"], e["matched_at"] = info, self.clock()

    def status(self, uid: int) -> dict:
        self.sweep()
        e = self.q.get(uid)
        if not e:
            return {"status": "idle"}
        if e["match"]:
            return {"status": "matched", "match": e["match"]}
        waited = self.clock() - e["since"]
        w = window(waited)
        return {"status": "queued", "waited": round(waited, 1), "window": None if w == float("inf") else int(w), "rating": e["rating"], "in_queue": len(self.q)}

    def sweep(self) -> None:
        now = self.clock()
        for u in [u for u, e in self.q.items() if e["match"] and now - e["matched_at"] > MATCH_KEEP_SECONDS]:
            del self.q[u]
