# -*- coding: utf-8 -*-
"""M1 — Chemistry Draft (2–4 oyuncu): yılan (snake) draft, herkes 5 kişilik takım kurar, en uyumlu takım kazanır.

Havuz: tek sezonluk skor tablosundan (chemistry.eligible: üst-60 overall) tohumlu N*5+4 oyuncu. Sıra yılan düzeninde
(1..N, N..1, ...), 5 tur; her seçim TURN_SECONDS sürer, süre dolarsa (ya da sıradaki oyuncu bağlantısızsa) sunucu en iyi
kalan oyuncuyu (overall) otomatik seçer. Seçimler herkese açıktır (draft'ın doğası) — ama havuz görünümünde SKOR yok.

Puan: her takımın `lineup_score`'u (= /api/lineup-compat formülü, chemistry.combo_score). Ham skorlar dar aralıkta
olduğundan havuzdan tohumlu 300 rastgele beşli + final takımları üzerinde min-max normalize edilir (0-100); kazanan ham
skoru en yüksek takım (eşitlik paylaşılır). Sonuç (herkesin beşlisi, skorlar, çift notları) yalnız draft bitince açılır.
"""

from __future__ import annotations

import secrets
from itertools import combinations
from typing import Callable

import pandas as pd

from src.arcade import chemistry as ch
from src.arcade.common import rng
from src.arcade.rooms import Driver, Player, Room, RoomError

TURN_SECONDS = 20
REVEAL_SECONDS = 45
PER_TEAM = 5
EXTRA_POOL = 4
NORM_SAMPLES = 300


def snake_order(n_players: int, per_team: int = PER_TEAM) -> list[int]:
    """Oyuncu indeks sırası: 0..n-1, n-1..0, ... (per_team tur)."""
    out: list[int] = []
    for r in range(per_team):
        seq = list(range(n_players))
        out += seq if r % 2 == 0 else seq[::-1]
    return out


class ChemistryDraft(Driver):
    min_players, max_players = 2, 4

    def __init__(self, source: Callable[[str], tuple], turn_seconds: int = TURN_SECONDS, reveal_seconds: int = REVEAL_SECONDS):
        self.source = source                      # seed -> (skor tablosu, affinity | None, sezon)
        self.turn_seconds = turn_seconds
        self.reveal_seconds = reveal_seconds

    # ── yaşam döngüsü ──────────────────────────────────────────────────────

    def start(self, room: Room, now: float) -> None:
        n = len(room.players)
        seed = secrets.token_hex(5)
        table, aff, season = self.source(seed)
        cand = ch.eligible(table)
        size = n * PER_TEAM + EXTRA_POOL
        if len(cand) < size:
            raise RoomError("Not enough eligible players for a draft", "not_available")
        rows = ch._rows(cand)
        r = rng("chemistry-draft", "pool", seed)
        pick_idx = sorted(r.sample(range(len(rows)), size))
        rows = [rows[i] for i in pick_idx]
        room.data = {"rows": rows, "aff": aff, "season": season, "seed": seed, "order": snake_order(n),
                     "pick_no": 0, "owner": {}, "results": None}          # owner: havuz indeksi -> pid
        for p in room.players:
            p.score = 0
        self._arm_turn(room, now)

    def dump(self, room: Room, now: float) -> dict:
        return {k: v for k, v in room.data.items() if k != "aff"}      # affinity matrisi büyük/serileştirilemez → tohumdan yeniden üretilir

    def load(self, room: Room, data: dict, t0: float) -> None:
        _, aff, _ = self.source(data["seed"])                          # aynı tohum → aynı affinity (bkz. _draft_source)
        room.data = {**data, "aff": aff}

    def _turn_pid(self, room: Room) -> str:
        d = room.data
        return room.players[d["order"][d["pick_no"]]].pid

    def _arm_turn(self, room: Room, now: float) -> None:
        room.state = "playing"
        room.deadline = now + self.turn_seconds

    def _remaining(self, room: Room) -> list[int]:
        return [i for i in range(len(room.data["rows"])) if i not in room.data["owner"]]

    def _best_available(self, room: Room) -> int:
        rows = room.data["rows"]
        return sorted(self._remaining(room), key=lambda i: (-rows[i]["overall_score"], rows[i]["PLAYER_NAME"]))[0]

    def _take(self, room: Room, idx: int, now: float) -> None:
        d = room.data
        d["owner"][idx] = self._turn_pid(room)
        d["pick_no"] += 1
        room.round_no = d["pick_no"] // len(room.players) + 1
        if d["pick_no"] >= len(d["order"]):
            self._finish_draft(room, now)
        else:
            self._arm_turn(room, now)

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        if room.state != "playing":
            raise RoomError("The draft is over", "not_playing")
        if msg.get("a") != "pick":
            raise RoomError("Unknown action", "bad_message")
        if player.pid != self._turn_pid(room):
            raise RoomError("It's not your turn", "not_your_turn")
        rows = room.data["rows"]
        by = {p["PLAYER_NAME"]: i for i, p in enumerate(rows)}
        name = msg.get("name")
        if name not in by or by[name] in room.data["owner"]:
            raise RoomError("That player isn't available", "unavailable")
        self._take(room, by[name], now)

    def tick(self, room: Room, now: float) -> bool:
        if room.state == "round_reveal":
            if room.deadline is not None and now >= room.deadline:
                room.state, room.deadline = "finished", None
                return True
            return False
        if room.state != "playing":
            return False
        cur = next(p for p in room.players if p.pid == self._turn_pid(room))
        gone = not cur.connected and cur.disconnected_at is not None and now - cur.disconnected_at >= 3
        if now >= (room.deadline or now + 1) or gone:                    # süre doldu / sıradaki 3 sn'dir yok: otomatik seçim
            self._take(room, self._best_available(room), now)
            return True
        return False

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        pass                                                          # bağlantısız oyuncunun sıraları tick'te otomatik

    # ── sonuç ──────────────────────────────────────────────────────────────

    def _finish_draft(self, room: Room, now: float) -> None:
        d = room.data
        rows, aff = d["rows"], d["aff"]
        teams = {p.pid: sorted(i for i, pid in d["owner"].items() if pid == p.pid) for p in room.players}
        raw = {pid: ch.combo_score(rows, tuple(idx), aff) for pid, idx in teams.items()}
        r = rng("chemistry-draft", "norm", d["seed"])
        sample = {tuple(sorted(r.sample(range(len(rows)), PER_TEAM))) for _ in range(NORM_SAMPLES)}
        vals = [ch.combo_score(rows, t, aff) for t in sample] + list(raw.values())
        lo, hi = min(vals), max(vals)
        span = hi - lo
        best = max(raw.values())
        d["results"] = {
            pid: {"team": idx, "raw": round(raw[pid], 4), "pct": round(100.0 * (raw[pid] - lo) / span, 1) if span > 1e-12 else 100.0,
                  "winner": raw[pid] >= best - 1e-9, "archetypes": len({rows[i]["primary_arch"] for i in idx}),
                  "notes": ch.pair_notes(rows, tuple(idx), aff)} for pid, idx in teams.items()}
        for p in room.players:
            p.score = d["results"][p.pid]["pct"]
        room.state, room.deadline = "round_reveal", now + self.reveal_seconds

    # ── görünüm ────────────────────────────────────────────────────────────

    def view(self, room: Room, player: Player) -> dict:
        d = room.data
        rows = d["rows"]
        pub = ch.public_puzzle({"players": rows}, d["season"])                      # kimlik + arketip + kart — SKOR YOK
        drafting = room.state == "playing"
        out = {
            "season": d["season"], "pick_no": d["pick_no"], "total_picks": len(d["order"]), "per_team": PER_TEAM,
            "turn": self._turn_pid(room) if drafting else None,
            "pool": [pub[i] for i in self._remaining(room)],
            "teams": {p.pid: [pub[i] for i in sorted((i for i, pid in d["owner"].items() if pid == p.pid))] for p in room.players},
        }
        res = d["results"]
        if res and room.state in ("round_reveal", "finished"):
            out["results"] = {pid: {"raw": v["raw"], "pct": v["pct"], "winner": v["winner"], "archetypes": v["archetypes"],
                                    "notes": v["notes"]} for pid, v in res.items()}
        return out
