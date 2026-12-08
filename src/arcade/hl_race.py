# -*- coding: utf-8 -*-
"""M2 — Higher/Lower Race (2–4 oyuncu): herkes AYNI 10 turluk zinciri aynı anda oynar, doğru + hızlı cevap puan kazanır.

Her turda ortak iki kart + soru gösterilir (higher_lower.public_round: DEĞER YOK). Oyuncu "left"/"right" kilitler;
herkes cevaplayınca (bağlı olanlar) ya da süre dolunca sunucu turu açar: doğru cevap + değerler + herkesin seçimi.
Puan: doğru = 100 + hız bonusu (kalan sürenin payı × 50); yanlış/boş = 0. Kazanan en yüksek toplam (eşitlik paylaşılır).
Anti-hile: başkalarının seçimi tur açılana dek gitmez (yalnızca "cevapladı" bayrağı), doğru cevap/değerler tur açılana dek yok;
süre ve puan sunucuda. Zincir tohumlu (sunucu üretir), tur sonrası zincir yeniden yürütülür (hl.round_state).
"""

from __future__ import annotations

import secrets
from typing import Callable

from src.arcade import higher_lower as hl
from src.arcade.rooms import Driver, Player, Room, RoomError

ROUNDS = 10
ROUND_SECONDS = 12
REVEAL_SECONDS = 4
FINAL_SECONDS = 45
BASE_POINTS, SPEED_BONUS = 100, 50
MODE = "daily"                         # 10 turda daralan zorluk penceresi


def points(correct: bool, left_s: float, total_s: float = ROUND_SECONDS) -> int:
    if not correct:
        return 0
    frac = max(0.0, min(1.0, left_s / total_s)) if total_s > 0 else 0.0
    return BASE_POINTS + int(round(SPEED_BONUS * frac))


class HLRace(Driver):
    min_players, max_players = 2, 4

    def __init__(self, source: Callable[[], hl.Pool], round_seconds: int = ROUND_SECONDS,
                 reveal_seconds: int = REVEAL_SECONDS, final_seconds: int = FINAL_SECONDS):
        self.source = source                      # () -> hl.Pool (testlerde monkeypatch)
        self.round_seconds, self.reveal_seconds, self.final_seconds = round_seconds, reveal_seconds, final_seconds

    # ── yaşam döngüsü ──────────────────────────────────────────────────────

    def start(self, room: Room, now: float) -> None:
        self.source()                              # veri yoksa burada hata (oda başlamaz)
        room.data = {"key": "race-" + secrets.token_hex(5), "i": 0, "answers": {}, "reveal": None, "final": False, "history": []}
        for p in room.players:
            p.score = 0
        self._arm(room, now)

    def _arm(self, room: Room, now: float) -> None:
        room.state, room.round_no = "playing", room.data["i"] + 1
        room.deadline = now + self.round_seconds
        room.data["answers"], room.data["reveal"] = {}, None

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        if room.state != "playing":
            raise RoomError("Wait for the next round", "not_playing")
        if msg.get("a") != "answer" or msg.get("side") not in ("left", "right"):
            raise RoomError("Unknown action", "bad_message")
        d = room.data
        if player.pid in d["answers"]:
            raise RoomError("You already locked in an answer", "already_answered")
        d["answers"][player.pid] = (msg["side"], max(0.0, (room.deadline or now) - now))
        if self._all_in(room):
            self._resolve(room, now)

    def _all_in(self, room: Room) -> bool:
        live = [p for p in room.players if p.connected]
        return bool(live) and all(p.pid in room.data["answers"] for p in live)

    def tick(self, room: Room, now: float) -> bool:
        if room.state == "playing":
            if now >= (room.deadline or now + 1) or self._all_in(room):
                self._resolve(room, now)
                return True
            return False
        if room.state == "round_reveal" and room.deadline is not None and now >= room.deadline:
            if room.data["final"]:
                room.state, room.deadline = "finished", None
            else:
                room.data["i"] += 1
                self._arm(room, now)
            return True
        return False

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        if room.state == "playing" and self._all_in(room):
            self._resolve(room, now)

    # ── tur sonucu ─────────────────────────────────────────────────────────

    def _resolve(self, room: Room, now: float) -> None:
        d = room.data
        chk = hl.check_answer(self.source(), MODE, d["key"], d["i"], "left")      # doğru cevap + değerler (pick önemsiz)
        picks = {}
        for p in room.players:
            side, left_s = d["answers"].get(p.pid, (None, 0.0))
            ok = side is not None and side == chk["answer"]
            pts = points(ok, left_s, self.round_seconds)
            p.score += pts
            picks[p.pid] = {"side": side, "correct": ok, "points": pts}
        d["reveal"] = {"i": d["i"], "answer": chk["answer"], "unit": chk["unit"], "left_value": chk["left_value"],
                       "right_value": chk["right_value"], "picks": picks}
        d["history"].append({pid: v["correct"] for pid, v in picks.items()})
        d["final"] = d["i"] + 1 >= ROUNDS
        room.state = "round_reveal"
        room.deadline = now + (self.final_seconds if d["final"] else self.reveal_seconds)

    # ── görünüm ────────────────────────────────────────────────────────────

    def view(self, room: Room, player: Player) -> dict:
        d = room.data
        out = {"total": ROUNDS, "i": d["i"], "final": d["final"] and room.state in ("round_reveal", "finished"),
               "round": hl.public_round(self.source(), MODE, d["key"], d["i"]),
               "answered": sorted(d["answers"]) if room.state == "playing" else [],
               "my_side": d["answers"].get(player.pid, (None,))[0] if room.state == "playing" else None,
               "scores": {p.pid: p.score for p in room.players}}
        if d["reveal"] and room.state in ("round_reveal", "finished"):
            out["reveal"] = d["reveal"]
        if out["final"]:
            best = max(p.score for p in room.players)
            out["winners"] = [p.pid for p in room.players if p.score >= best]
            out["history"] = d["history"]
        return out
