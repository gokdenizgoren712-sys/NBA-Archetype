# -*- coding: utf-8 -*-
"""M4 — Deal or Dunk Showdown (2–4 oyuncu): herkes AYNI 26 kutuluk Classic tahtayı eşzamanlı, ayrı ayrı oynar; en yüksek skor kazanır.

Sunucu-otoriter: her oyuncunun durumu `deal.act` durum makinesiyle sunucuda; kapalı kutu değerleri HİÇBİR görünümde yok.
Rakipler yalnızca ilerleme görür (faz/tur/açılan kutu sayısı/bitirdi mi) — hangi kutuyu seçtikleri, açtıkları, aldıkları teklif
oyun bitene dek gizli (aynı tahta olduğu için sızıntı olmasın). Herkes bitince ya da toplam süre dolunca (kalanlar otomatik
oynatılır: kutu seç/aç → teklifi al) sonuç açılır: herkesin kalan oyuncusu, değeri, yolu (deal/swap/keep), skoru. Eşitlik paylaşılır.
"""

from __future__ import annotations

import secrets
from typing import Callable

import pandas as pd

from src.arcade import deal as dl
from src.arcade.rooms import Driver, Player, Room, RoomError

TOTAL_SECONDS = 480
ACTIONS = ("pick", "open", "deal", "dunk", "swap", "keep")


class DealShowdown(Driver):
    min_players, max_players = 2, 4

    def __init__(self, source: Callable[[], pd.DataFrame], total_seconds: int = TOTAL_SECONDS):
        self.source = source                       # () -> deal havuzu (testlerde monkeypatch)
        self.total_seconds = total_seconds

    def start(self, room: Room, now: float) -> None:
        self.source()
        key = "showdown-" + secrets.token_hex(5)
        room.data = {"key": key, "states": {p.pid: dl.new_state("classic", key) for p in room.players}, "results": None}
        for p in room.players:
            p.score = 0
        room.state, room.round_no, room.deadline = "playing", 1, now + self.total_seconds

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        if room.state != "playing":
            raise RoomError("The showdown is over", "not_playing")
        a = msg.get("a")
        if a not in ACTIONS:
            raise RoomError("Unknown action", "bad_message")
        st = room.data["states"][player.pid]
        if dl.is_done(st):
            raise RoomError("You're done — wait for the others", "already_done")
        box = msg.get("box")
        if box is not None and (isinstance(box, bool) or not isinstance(box, int)):
            raise RoomError("Bad box", "bad_message")
        try:
            room.data["states"][player.pid] = dl.act(self.source(), st, a, box)
        except ValueError as e:
            raise RoomError(str(e), "bad_move")
        if dl.is_done(room.data["states"][player.pid]):
            player.score = dl.score(self.source(), room.data["states"][player.pid])
        if all(dl.is_done(s) for s in room.data["states"].values()):
            self._finish(room)

    def tick(self, room: Room, now: float) -> bool:
        if room.state == "playing" and now >= (room.deadline or now + 1):
            pool = self.source()
            for p in room.players:                  # kalanlar otomatik: kutu seç/aç, teklifi al, final'de koru
                st = room.data["states"][p.pid]
                guard = 0
                while not dl.is_done(st) and guard < 200:
                    guard += 1
                    st = dl.act(pool, st, *self._auto(pool, st))
                room.data["states"][p.pid] = st
                p.score = dl.score(pool, st)
            self._finish(room)
            return True
        return False

    @staticmethod
    def _auto(pool, st) -> tuple:
        ph = st["phase"]
        if ph == "pick":
            return "pick", 0
        if ph == "open":
            boxes = dl._boxes(pool, st)
            return "open", next(b for b in range(len(boxes)) if b != st["mine"] and b not in st["opened"])
        if ph == "offer":
            return "deal", None
        return "keep", None

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        pass                                        # bağlantısız oyuncu süre dolunca otomatik oynatılır

    def _finish(self, room: Room) -> None:
        pool = self.source()
        res = {}
        for p in room.players:
            st = room.data["states"][p.pid]
            res[p.pid] = {"score": dl.score(pool, st), "end": dl._end_card(pool, st["results"][0])}
        best = max(r["score"] for r in res.values())
        for pid, r in res.items():
            r["winner"] = r["score"] >= best
        room.data["results"] = res
        room.state, room.deadline = "finished", None

    def view(self, room: Room, player: Player) -> dict:
        d, pool = room.data, self.source()
        out = {"me": dl.view(pool, d["states"][player.pid]), "over": room.state == "finished",
               "others": {p.pid: {"phase": s["phase"], "round": s["round"] + 1, "opened": len(s["opened"]), "done": dl.is_done(s)}
                          for p in room.players if p.pid != player.pid for s in [d["states"][p.pid]]}}
        if d["results"]:
            out["results"] = d["results"]
        return out
