# -*- coding: utf-8 -*-
"""M3 — Daily Player Duel (2–4 oyuncu): herkes AYNI gizli oyuncuyu ayrı ayrı bulmaya çalışır (8 tahmin).

Her oyuncu kendi tahminlerini ve TAM geri bildirimini (ad, değer, ok) yalnız kendi görünümünde görür. Rakiplere yalnızca
renk ızgarası gider (7 sütun × durum: green/yellow/gray/na) — ad, değer, ok YOK; böylece rakibin tahminleri cevabı sızdırmaz.
Cevap kartı oyun bitene dek hiçbir görünümde yok. Puan: çözen = 9 − tahmin sayısı, çözemeyen 0; eşitlikte önce çözen kazanır.
Bitiş: herkes çözdü/hakkı bitti ya da toplam süre doldu; ilk çözümden sonra kalanlara GRACE sn tanınır.
"""

from __future__ import annotations

import secrets
from typing import Callable

from src.arcade import daily_player as dpl
from src.arcade.rooms import Driver, Player, Room, RoomError

TOTAL_SECONDS = 240
GRACE_SECONDS = 20
MAX_GUESSES = dpl.MAX_GUESSES


def points(n_guesses: int, solved: bool) -> int:
    return (MAX_GUESSES + 1 - n_guesses) if solved else 0


class DPDuel(Driver):
    min_players, max_players = 2, 4

    def __init__(self, source: Callable[[], dict], total_seconds: int = TOTAL_SECONDS, grace_seconds: int = GRACE_SECONDS):
        self.source = source                       # () -> kayıtlar sözlüğü (testlerde monkeypatch)
        self.total_seconds, self.grace_seconds = total_seconds, grace_seconds

    def start(self, room: Room, now: float) -> None:
        recs = self.source()
        answer = dpl.pick_answer(recs, "duel-" + secrets.token_hex(5))
        room.data = {"answer": answer, "guesses": {p.pid: [] for p in room.players}, "solved_at": {}, "winner": []}
        for p in room.players:
            p.score = 0
        room.state, room.round_no, room.deadline = "playing", 1, now + self.total_seconds

    def dump(self, room: Room, now: float) -> dict:
        d = room.data       # solved_at mutlak (monotonic) saat → yaşa çevir
        return {**d, "solved_at": {pid: now - t for pid, t in d["solved_at"].items()}}

    def load(self, room: Room, data: dict, t0: float) -> None:
        room.data = {**data, "solved_at": {pid: t0 - age for pid, age in data["solved_at"].items()}}

    def _done(self, room: Room, pid: str) -> bool:
        d = room.data
        return pid in d["solved_at"] or len(d["guesses"][pid]) >= MAX_GUESSES

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        if room.state != "playing":
            raise RoomError("The duel is over", "not_playing")
        if msg.get("a") != "guess":
            raise RoomError("Unknown action", "bad_message")
        d = room.data
        if self._done(room, player.pid):
            raise RoomError("You're done — wait for the others", "already_done")
        recs = self.source()
        name = dpl.resolve_name(recs, str(msg.get("name") or ""))
        if name is None:
            raise RoomError("Unknown player", "unknown_player")
        mine = d["guesses"][player.pid]
        if any(g["guess"]["name"] == name for g in mine):
            raise RoomError("You already guessed that player", "duplicate")
        ev = dpl.evaluate(recs, d["answer"], name)
        mine.append({"guess": ev["guess"], "cells": ev["cells"], "correct": ev["correct"]})
        if ev["correct"]:
            d["solved_at"][player.pid] = now
            player.score = points(len(mine), True)
            if len(d["solved_at"]) == 1:           # ilk çözüm: kalanlara kısa süre
                room.deadline = min(room.deadline or now + self.grace_seconds, now + self.grace_seconds)
        self._maybe_finish(room, now)

    def _maybe_finish(self, room: Room, now: float) -> None:
        if all(self._done(room, p.pid) for p in room.players):
            self._finish(room)

    def tick(self, room: Room, now: float) -> bool:
        if room.state == "playing" and now >= (room.deadline or now + 1):
            self._finish(room)
            return True
        return False

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        pass                                        # bağlantısız oyuncu süre/hak dolunca biter

    def _finish(self, room: Room) -> None:
        d = room.data
        solvers = [p for p in room.players if p.pid in d["solved_at"]]
        if solvers:
            best = max(p.score for p in solvers)
            top = [p for p in solvers if p.score == best]
            first = min(d["solved_at"][p.pid] for p in top)
            d["winner"] = [p.pid for p in top if d["solved_at"][p.pid] == first]
        room.state, room.deadline = "finished", None

    # ── görünüm ────────────────────────────────────────────────────────────

    def view(self, room: Room, player: Player) -> dict:
        d = room.data
        over = room.state == "finished"
        out = {"max": MAX_GUESSES, "me": d["guesses"][player.pid], "over": over,
               "solved": player.pid in d["solved_at"],
               "others": {p.pid: {"grid": [[g["cells"][c]["state"] for c in dpl.COLUMNS] for g in d["guesses"][p.pid]],
                                  "solved": p.pid in d["solved_at"], "done": self._done(room, p.pid)}
                          for p in room.players if p.pid != player.pid},
               "scores": {p.pid: p.score for p in room.players}}
        if over:
            out["winner"] = d["winner"]
            out["answer"] = dpl.reveal(self.source()[d["answer"]])
        return out
