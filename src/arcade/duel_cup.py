# -*- coding: utf-8 -*-
"""Kart Düellosu — turnuva (Cup) özel odası (D3a): 3–4 kişi, tohumlu eleme. Oda oyunu `card-duel-cup`.

Lobide herkes destesini gönderir (özel oda ile aynı doğrulama). Tohum sunucuda rastgele. 4 kişi: yarı final ×2 (1v4, 2v3, EŞZAMANLI) + final.
3 kişi: en yüksek tohum yarı finali BAY geçer; 2v3 yarı final, kazanan 1. tohumla finalde. Her maç ortak koşucuyla (duel_run) oynanır: 30 sn sayaç → AI,
60 sn kopma/ayrılma → kalıcı AI. Bekleyen/elenen oyuncular İZLEYİCİ görünümü alır (duel_run.public_view: yalnız açılmış kartlar + skor + log).
Puan: şampiyon 4, finalist 3, yarı final kaybedenler 2 (player.score); girişliler için arcade_runs mode='cup' (api katmanı).
"""

from __future__ import annotations

from typing import Optional

from src.arcade import duel as dq
from src.arcade import duel_run as DR
from src.arcade import match as M
from src.arcade.common import rng
from src.arcade.duel_room import DeckLobby, _code
from src.arcade.rooms import RECONNECT_SECONDS, Player, Room, RoomError
from src.arcade.teams import team_identity

GAME = "card-duel-cup"
POINTS = {"champion": 4, "runner_up": 3, "semi": 2}


class CupDriver(DeckLobby):
    min_players, max_players = 3, 4
    _now = 0.0                                          # son görülen saat (görünümde kendi maçımın kalan süresi için; ~1 sn sapma)

    # ── lobi ────────────────────────────────────────────────────────────────
    def can_start(self, room: Room) -> None:
        live = [p for p in room.players if p.connected]
        if not 3 <= len(live) <= 4:
            raise RoomError("A cup needs three or four players", "cup_size", "room.cup_size")
        miss = [p.name for p in live if p.token not in self._decks(room)]
        if miss:
            raise RoomError(f"{', '.join(miss)} still need{'s' if len(miss) == 1 else ''} to pick a deck", "deck_missing", "room.deck_missing", {"names": ", ".join(miss)})

    # ── başlangıç / ağaç ─────────────────────────────────────────────────────────
    def start(self, room: Room, now: float) -> None:
        self._now = now
        d = self._decks(room)
        seed = M.new_seed()
        toks = [p.token for p in room.players]
        order = sorted(toks, key=lambda t: rng(seed, "cup-seed", t).random())          # tohum sırası (sunucu rastgele)
        for p in room.players:
            p.score = 0
        data = {"decks": d, "seed": seed, "seeds": order, "ai": {t: False for t in toks}, "matches": {}, "order": [], "saved": False}
        if len(order) == 4:
            data["matches"] = {"SF1": self._m("SF1", "semi", order[0], order[3]), "SF2": self._m("SF2", "semi", order[1], order[2]),
                               "F": {**self._m("F", "final", None, None), "from": ["SF1", "SF2"]}}
        else:                                                                           # 3 kişi: 1. tohum bay
            data["matches"] = {"SF1": self._m("SF1", "semi", order[1], order[2]), "F": {**self._m("F", "final", order[0], None), "from": ["SF1"]}}
        data["order"] = list(data["matches"])
        room.data = data
        room.state, room.round_no = "playing", 1
        for mid in data["order"]:
            m = data["matches"][mid]
            if m["a"] and m["b"]:
                self._open(room, m, now)
        self._sync(room)

    @staticmethod
    def _m(mid, stage, a, b) -> dict:
        return {"id": mid, "stage": stage, "a": a, "b": b, "run": None, "winner": None, "from": []}

    def _name(self, room: Room, tok: Optional[str]) -> str:
        p = room.by_token(tok) if tok else None
        return p.name if p else "?"

    def _open(self, room: Room, m: dict, now: float) -> None:
        d = room.data
        run = DR.new_run(d["decks"][m["a"]], d["decks"][m["b"]], (self._name(room, m["a"]), self._name(room, m["b"])), seed=f"{d['seed']}:{m['id']}")
        run["ai"] = [bool(d["ai"][m["a"]]), bool(d["ai"][m["b"]])]
        m["run"] = run
        self._after(room, m, DR.advance(run, now, self.move_seconds), now)

    def _live(self, room: Room) -> list:
        return [m for m in room.data["matches"].values() if m["run"] and m["winner"] is None]

    def _side_of(self, m: dict, token: str) -> Optional[int]:
        return 0 if m["a"] == token else 1 if m["b"] == token else None

    def _after(self, room: Room, m: dict, done: bool, now: float) -> None:
        """Maç bittiyse kazananı yaz, hazır olan finali aç, turnuva bittiyse kapat."""
        if not done or m["winner"] is not None:
            return
        d = room.data
        m["winner"] = m["a"] if m["run"]["match"]["winner"] == 0 else m["b"]
        for f in d["matches"].values():
            if f["from"] and m["id"] in f["from"]:
                slot = ("a" if f["from"][0] == m["id"] else "b") if len(f["from"]) == 2 else "b"      # 3 kişi: a = bay geçen 1. tohum
                f[slot] = m["winner"]
                if f["a"] and f["b"] and f["run"] is None:
                    self._open(room, f, now)
        if m["id"] == "F":
            self._finish(room)

    def _finish(self, room: Room) -> None:
        d = room.data
        f = d["matches"]["F"]
        champ, runner = f["winner"], (f["a"] if f["winner"] == f["b"] else f["b"])
        semi_losers = [t for m in d["matches"].values() if m["stage"] == "semi" for t in (m["a"], m["b"]) if t != m["winner"]]
        for p in room.players:
            p.score = POINTS["champion"] if p.token == champ else POINTS["runner_up"] if p.token == runner else POINTS["semi"] if p.token in semi_losers else 0
        d["champion"] = champ
        room.state, room.deadline = "finished", None

    def _sync(self, room: Room) -> None:
        live = [t for m in self._live(room) for t in m["run"]["dl"] if t is not None]
        room.deadline = min(live) if live else None
        room.round_no = 2 if room.data["matches"]["F"]["run"] else 1

    # ── eylemler ─────────────────────────────────────────────────────────────
    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        self._now = now
        if room.state != "playing":
            raise RoomError("The cup is over", "not_playing", "room.cup_over")
        mv = msg.get("v")
        if not isinstance(mv, dict) or mv.get("type") not in ("lineup", "assign"):
            raise RoomError("Unknown move", "bad_message", "duel.unknown_move")
        m = next((x for x in self._live(room) if self._side_of(x, player.token) is not None), None)
        if m is None:
            raise RoomError("You are not playing a match right now — you are watching", "spectator", "room.spectator")
        side = self._side_of(m, player.token)
        if m["run"]["ai"][side]:
            raise RoomError("Your side is AI-controlled now", "ai_controlled", "room.ai_controlled")
        try:
            done = DR.act(m["run"], side, mv, now, self.move_seconds)
        except M.MatchError as e:
            raise _code(e)
        self._after(room, m, done, now)
        self._sync(room)

    def _set_ai(self, room: Room, token: str, now: float) -> None:
        d = room.data
        d["ai"][token] = True
        for m in self._live(room):
            side = self._side_of(m, token)
            if side is not None and not m["run"]["ai"][side]:
                self._after(room, m, DR.set_ai(m["run"], side, now, self.move_seconds), now)

    def tick(self, room: Room, now: float) -> bool:
        self._now = now
        if room.state != "playing":
            return False
        changed = False
        for p in room.players:
            if not room.data["ai"][p.token] and not p.connected and p.disconnected_at is not None and now - p.disconnected_at >= RECONNECT_SECONDS:
                self._set_ai(room, p.token, now)
                changed = True
        for m in list(self._live(room)):
            ch, done = DR.tick_moves(m["run"], now, self.move_seconds)
            if ch:
                changed = True
                self._after(room, m, done, now)
        if changed:
            self._sync(room)
        return changed

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        self._now = now
        if room.state == "playing" and room.data:
            self._set_ai(room, player.token, now)
            self._sync(room)

    # ── görünüm ──────────────────────────────────────────────────────────────
    def _bracket(self, room: Room) -> list:
        pid = lambda t: room.by_token(t).pid if t and room.by_token(t) else None
        ent = lambda t: {"pid": pid(t), "name": self._name(room, t)} if t else None
        out = []
        for mid in room.data["order"]:
            m = room.data["matches"][mid]
            st = m["run"]["match"] if m["run"] else None
            out.append({"id": mid, "stage": m["stage"], "a": ent(m["a"]), "b": ent(m["b"]), "live": bool(m["run"]) and m["winner"] is None,
                        "done": m["winner"] is not None, "score": list(st["score"]) if st else None, "winner_pid": pid(m["winner"])})
        return out

    def view(self, room: Room, player: Player, now: Optional[float] = None) -> dict:
        d = room.data
        mine = next((m for m in self._live(room) if self._side_of(m, player.token) is not None), None)
        out = {"cup": {"bracket": self._bracket(room), "champion_pid": room.by_token(d["champion"]).pid if d.get("champion") else None,
                       "seed_you": d["seeds"].index(player.token) + 1, "players": len(d["seeds"])},
               "role": "player" if mine else "spectator", "match": None, "watch": []}
        if mine:
            side = self._side_of(mine, player.token)
            opp = room.by_token(mine["b" if side == 0 else "a"])
            v = M.view(mine["run"]["match"], side)
            v["room"] = {"opponent": {"name": opp.name, "connected": opp.connected, "team": team_identity(f"online:{opp.name}")}, "ai_controlled": list(mine["run"]["ai"]),
                         "you_ai": mine["run"]["ai"][side], "opp_ai": mine["run"]["ai"][1 - side], "move_seconds": self.move_seconds,
                         "my_deadline": mine["run"]["dl"][side] is not None, "match_id": mine["id"],
                         "ms_left": None if mine["run"]["dl"][side] is None else max(0, int((mine["run"]["dl"][side] - self._now) * 1000))}
            out["match"] = v
        for m in self._live(room):                                              # izlenebilir (kendi maçım dışındaki) canlı maçlar: yalnız herkese açık görünüm
            if m is not mine:
                out["watch"].append({"id": m["id"], "view": DR.public_view(m["run"])})
        return out

    # ── kalıcılık ─────────────────────────────────────────────────────────────
    def dump(self, room: Room, now: float) -> dict:
        d = room.data
        if "matches" not in d:
            return d
        return {**d, "matches": {k: {**m, "run": DR.dump(m["run"], now) if m["run"] else None} for k, m in d["matches"].items()}}

    def load(self, room: Room, data: dict, t0: float) -> None:
        if "matches" not in data:
            room.data = data
            return
        room.data = {**data, "matches": {k: {**m, "run": DR.load(m["run"], t0) if m["run"] else None} for k, m in data["matches"].items()}}
