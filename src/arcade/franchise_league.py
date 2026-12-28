# -*- coding: utf-8 -*-
"""Franchise R4 L2 — Ortak Draft Ligi oda sürücüsü (`franchise-league`, 2–4 kişi). Motor: franchise.py (çok insanlı, saf). Bu dosya yalnız zamanlama + oda sözleşmesi.

Akış: lobi (yalnız hazır) → start: new_run(humans=n), insan = katılım sırası, 5 sezon → sürücü döngüsü `_advance`:
 draft: yılan sıra, hamle 45 sn → league_bot_pick · roster: 60 sn → AI otomatik kadro (auto_roster) · karar anı: 30 sn → varsayılan seçenek ·
 insan takas teklifi: 60 sn → düşer · playoff taktik: 30 sn → "zone" · sezon sonu: herkes "next_season" onayı ya da 25 sn → sonraki sezon ·
 sezon simü sunucuda otomatik (herkes hazır ve bekleyen karar yokken, bloklar arası SIM_GAP). Kopma (RECONNECT_SECONDS) ya da ayrılma → o insan KALICI AI.
Gizlilik: view(player) = franchise.view(st, me) (yalnız kendi teklif/vitrin/karar/takas içeriği) + oda meta; başkasının gizli içeriği hiçbir karede yok."""

from __future__ import annotations

import secrets
from typing import Callable, Optional

from src.arcade import franchise as FR
from src.arcade.rooms import RECONNECT_SECONDS, Driver, Player, Room, RoomError

GAME = "franchise-league"
LEAGUE_SEASONS = 5
DRAFT_SECONDS, ROSTER_SECONDS, DECISION_SECONDS, HTRADE_SECONDS, TACTIC_SECONDS, NEXT_SECONDS = 45, 60, 30, 60, 30, 25
SIM_GAP = 1.5                                    # sezon simü blokları arası (istemci akışı izlesin)
DEFAULT_TACTIC = "zone"
CLIENT_ACTIONS = frozenset({"draft_pick", "set_roster", "joker_pick", "joker_drop", "market_buy", "trade_propose", "trade_accept", "trade_decline",
                            "decision_choose", "htrade_propose", "htrade_answer", "series_tactic", "next_season"})


class FranchiseLeagueDriver(Driver):
    min_players, max_players = 2, 4
    _now = 0.0

    def __init__(self, universe: Optional[Callable] = None):
        self.U = universe or FR._universe

    # ── yardımcılar ─────────────────────────────────────────────────────────────
    @staticmethod
    def _me(room: Room, token: str) -> int:
        return room.data["me"][token]

    @staticmethod
    def _tok(room: Room, me: int) -> str:
        return next(t for t, i in room.data["me"].items() if i == me)

    def _ai(self, room: Room, me: int) -> bool:
        return bool(room.data["ai"][self._tok(room, me)])

    def _act(self, room: Room, action: dict, me: int) -> None:
        FR.act(self.U(), room.data["st"], action, me)

    # ── başlangıç ───────────────────────────────────────────────────────────────
    def start(self, room: Room, now: float) -> None:
        self._now = now
        n = len(room.players)
        st = FR.new_run(self.U(), secrets.token_hex(8), "campaign", None, humans=n)
        st["total"], st["mode"] = LEAGUE_SEASONS, "league"
        for i, p in enumerate(room.players):
            st["teams"][i]["ident"]["name"] = p.name
            p.score = 0
        room.data = {"st": st, "me": {p.token: i for i, p in enumerate(room.players)}, "ai": {p.token: False for p in room.players}, "dl": {}, "ack": [], "done": False}
        room.round_no = 1
        self._advance(room, now)

    # ── eylemler ─────────────────────────────────────────────────────────────────
    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        self._now = now
        if room.state != "playing":
            raise RoomError("The league is over", "not_playing", "room.league_over")
        v = msg.get("v")
        if not isinstance(v, dict) or v.get("type") not in CLIENT_ACTIONS:
            raise RoomError("Unknown move", "bad_message", "duel.unknown_move")
        d = room.data
        me = self._me(room, player.token)
        if d["ai"][player.token]:
            raise RoomError("An AI took over your team", "ai_controlled", "room.ai_took_over")
        if v["type"] == "next_season":
            if d["st"]["phase"] != "season_end":
                raise RoomError("The season is not over", "bad_phase", "franchise.season_not_over")
            if me not in d["ack"]:
                d["ack"].append(me)
        else:
            try:
                self._act(room, v, me)
            except FR.FranchiseError as e:
                raise RoomError(str(e), e.code, e.ec, e.params)
        self._advance(room, now)

    def tick(self, room: Room, now: float) -> bool:
        self._now = now
        if room.state != "playing":
            return False
        d = room.data
        changed = False
        for p in room.players:                                   # kopma → kalıcı AI
            if not d["ai"][p.token] and not p.connected and p.disconnected_at is not None and now - p.disconnected_at >= RECONNECT_SECONDS:
                d["ai"][p.token] = True
                changed = True
        return self._advance(room, now) or changed

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        self._now = now
        if room.state == "playing" and room.data:
            room.data["ai"][player.token] = True
            self._advance(room, now)

    # ── zamanlayıcı/otomasyon döngüsü ───────────────────────────────────────────────
    def _advance(self, room: Room, now: float) -> bool:
        d = room.data
        st, dl, U = d["st"], d["dl"], self.U()
        hs = FR._humans(st)
        changed = False
        for _ in range(400):
            ph = st["phase"]
            if ph == "draft":
                who = FR.league_on_clock(st)
                if who is None:
                    break
                if self._ai(room, who) or now >= dl.get("draft", float("inf")):
                    self._act(room, {"type": "draft_pick", "id": FR.league_bot_pick(U, st)}, who)
                    dl.pop("draft", None)
                    changed = True
                    continue
                dl.setdefault("draft", now + DRAFT_SECONDS)
                break
            if ph == "roster":
                dl.setdefault("roster", now + ROSTER_SECONDS)
                for o in [x for x in st["htrades"] if x["status"] == "open"]:             # insan takas teklifleri
                    if self._ai(room, o["to"]):
                        self._act(room, {"type": "htrade_answer", "accept": False}, o["to"])
                        changed = True
                    elif now >= dl.setdefault(f"ht:{o['id']}", now + HTRADE_SECONDS):
                        self._act(room, {"type": "htrade_expire"}, 0)
                        changed = True
                moved = False
                for m in hs:
                    if m not in st["ready"] and (self._ai(room, m) or now >= dl["roster"]):
                        self._act(room, {"type": "set_roster", "order": FR.auto_roster(U, st, m)}, m)
                        changed = moved = True
                if st["phase"] != "roster":
                    for k in [k for k in dl if k == "roster" or k.startswith("ht:")]:
                        dl.pop(k)
                    continue
                if moved:
                    continue
                break
            if ph == "regular":
                acted = False
                for m in hs:
                    if FR._H(st, m)["pending"]:
                        key = f"dec:{m}"
                        if self._ai(room, m) or now >= dl.setdefault(key, now + DECISION_SECONDS):
                            self._act(room, FR.default_decision(FR._H(st, m)) , m)
                            dl.pop(key, None)
                            acted = changed = True
                if acted:
                    continue
                if any(FR._H(st, m)["pending"] for m in hs):
                    break
                if now >= dl.get("sim", 0):
                    self._act(room, {"type": "sim_block"}, 0)
                    dl["sim"] = now + SIM_GAP
                    changed = True
                break
            if ph == "playoffs":
                po = st["playoffs"]
                dl.setdefault("tac", now + TACTIC_SECONDS)
                rd = po["round"]
                for m in hs:
                    hm = po["hs"][str(m)]
                    if hm["in"] and not hm["out"] and str(m) not in po["tactics"] and (self._ai(room, m) or now >= dl["tac"]):
                        self._act(room, {"type": "series_tactic", "tactic": DEFAULT_TACTIC}, m)
                        changed = True
                        if st["phase"] != "playoffs" or st["playoffs"]["round"] != rd:
                            break
                if st["phase"] != "playoffs" or st["playoffs"]["round"] != rd:
                    dl.pop("tac", None)
                    continue
                break
            if ph == "season_end":
                dl.setdefault("next", now + NEXT_SECONDS)
                need = [m for m in hs if not self._ai(room, m)]
                if all(m in d["ack"] for m in need) or now >= dl["next"]:
                    self._act(room, {"type": "next_season"}, 0)
                    d["ack"] = []
                    dl.pop("next", None)
                    room.round_no = st["season"]
                    changed = True
                    continue
                break
            if ph == "finished":
                self._finish(room)
                changed = True
            break
        self._set_deadline(room)
        return changed

    def _finish(self, room: Room) -> None:
        if room.state == "finished":
            return
        st = room.data["st"]
        for p in room.players:
            p.score = FR._H(st, room.data["me"][p.token])["score"]
        room.state, room.deadline = "finished", None

    def _set_deadline(self, room: Room) -> None:
        dl = room.data.get("dl", {})
        vals = [v for k, v in dl.items() if k != "sim"]
        room.deadline = min(vals) if vals and room.state == "playing" else None

    # ── görünüm ──────────────────────────────────────────────────────────────────
    def view(self, room: Room, player: Player) -> dict:
        d = room.data
        st = d["st"]
        me = self._me(room, player.token)
        v = FR.view(self.U(), st, me)
        dl, now = d["dl"], self._now
        ms = lambda k: max(0, int((dl[k] - now) * 1000)) if k in dl else None
        v["room"] = {"you": me, "ai": [bool(d["ai"][p.token]) for p in room.players], "total": st["total"],
                     "players": [{"team": i, "name": p.name, "connected": p.connected, "ai": bool(d["ai"][p.token]), "ready": i in st.get("ready", []) or i in d["ack"]}
                                 for i, p in enumerate(room.players)],
                     "timers": {"draft_ms": ms("draft"), "roster_ms": ms("roster"), "decision_ms": ms(f"dec:{me}"), "tactic_ms": ms("tac"), "next_ms": ms("next"),
                                "htrade_ms": {str(o["id"]): ms(f"ht:{o['id']}") for o in st["htrades"] if o["status"] == "open" and me in (o["from"], o["to"])}},
                     "on_clock": FR.league_on_clock(st), "next_acked": me in d["ack"]}
        return v

    # ── kalıcılık ────────────────────────────────────────────────────────────────
    def dump(self, room: Room, now: float) -> dict:
        d = room.data
        if "st" not in d:
            return d
        return {**d, "dl": {k: v - now for k, v in d["dl"].items()}}

    def load(self, room: Room, data: dict, t0: float) -> None:
        if "st" not in data:
            room.data = data
            return
        room.data = {**data, "dl": {k: t0 + v for k, v in data["dl"].items()}}
        self._now = t0
        self._set_deadline(room)
