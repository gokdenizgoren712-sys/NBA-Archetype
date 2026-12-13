# -*- coding: utf-8 -*-
"""Kart Düellosu — online 1v1 özel oda sürücüsü (D2). TAM 2 oyuncu; maç mantığı `match.py` (sunucu-otoriter).

Akış: lobi → her oyuncu destesini gönderir (`{"t":"action","v":{"type":"deck","cards":[12 id]}}`; kart id'leri sunucuda
çözülür + validate_deck; geçerli deste oyuncuyu hazır yapar) → host başlatır → `match.new_match(host, guest, seed=sunucu)`.
Taraf = katılım sırası (0 = host). Desteler maç bitene dek rakibe GİZLİ (match.view yalnız açılmış kartları verir).

Süre: bekleyen her hamle için HAMLE_SANIYE (lineup fazında taraf başına, eşleşmede sırası olan taraf). Dolunca
`match_ai.bot_move(..., "medium")` o hamleyi oynar (oyuncu kontrolde kalır). Bağlantı kopması RECONNECT_SECONDS içinde dönmezse
(ya da kasıtlı ayrılırsa) o taraf kalıcı olarak AI'ya geçer: bekleyen hamleler anında oynanır, geri dönse de kontrol geri verilmez.
Bitiş: state='finished', skorlar oyuncu score'una; api katmanı girişli oyuncular için arcade_runs'a (replay'li) yazar.
"""

from __future__ import annotations

from typing import Callable, Optional

from src.arcade import duel as dq
from src.arcade import match as M
from src.arcade import match_ai as AI
from src.arcade.common import rng
from src.arcade.rooms import RECONNECT_SECONDS, Driver, Player, Room, RoomError

GAME = "card-duel"
MOVE_SECONDS = 30


def _code(e: Exception) -> RoomError:
    return RoomError(str(e), "bad_move")


class CardDuelDriver(Driver):
    min_players, max_players = 2, 2

    def __init__(self, lookup: Callable[[str], Optional[dict]], move_seconds: int = MOVE_SECONDS):
        self.lookup = lookup                    # card_id -> kart dict (testlerde monkeypatch / enjekte)
        self.move_seconds = move_seconds

    # ── lobi ────────────────────────────────────────────────────────────────
    def _decks(self, room: Room) -> dict:
        return room.data.setdefault("decks", {})

    def lobby_action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        v = msg.get("v")
        if not isinstance(v, dict) or v.get("type") != "deck":
            raise RoomError("Send your deck first", "bad_message")
        ids = v.get("cards")
        if not isinstance(ids, list) or len(ids) != M.DECK_SIZE or not all(isinstance(i, str) and len(i) < 40 for i in ids):
            raise RoomError(f"A deck has {M.DECK_SIZE} cards", "bad_deck")
        cards = []
        for cid in ids:
            c = self.lookup(cid)
            if c is None:
                raise RoomError("Unknown card in your deck", "bad_deck")
            cards.append(c)
        try:
            M.validate_deck(cards)
        except M.MatchError as e:
            raise RoomError(str(e), "bad_deck")
        self._decks(room)[player.token] = dq.snapshot(cards)      # token anahtarı: pid lobiden ayrılıp gelenle yeniden kullanılabilir      # yalnız motorun kullandığı alanlar (replay için de bu saklanır)
        player.ready = True

    def can_start(self, room: Room) -> None:
        live = [p for p in room.players if p.connected]
        if len(live) != 2:
            raise RoomError("A card duel needs exactly two players", "exactly_two")
        miss = [p.name for p in live if p.token not in self._decks(room)]
        if miss:
            raise RoomError(f"{', '.join(miss)} still need{'s' if len(miss) == 1 else ''} to pick a deck", "deck_missing")

    def lobby_view(self, room: Room, player: Player) -> dict:
        d = self._decks(room)
        # yalnız "gönderildi mi" herkese; içerik yalnız kendine (kart id'leri)
        return {"deck_ready": {p.pid: p.token in d for p in room.players},
                "my_deck": [c["id"] for c in d.get(player.token, [])]}

    # ── maç ──────────────────────────────────────────────────────────────────
    def start(self, room: Room, now: float) -> None:
        a, b = room.players[0], room.players[1]
        d = self._decks(room)
        seed = M.new_seed()
        st = M.new_match(d[a.token], d[b.token], seed, names=(a.name, b.name))
        for p in room.players:
            p.score = 0
        room.data = {"decks": d, "match": st, "ai": [False, False], "dl": [None, None], "key": None, "saved": False}
        room.state, room.round_no = "playing", 1
        self._advance(room, now)

    def _side(self, room: Room, player: Player) -> int:
        return next(i for i, p in enumerate(room.players) if p.token == player.token)

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        if room.state != "playing":
            raise RoomError("The duel is over", "not_playing")
        mv = msg.get("v")
        if not isinstance(mv, dict) or mv.get("type") not in ("lineup", "assign"):
            raise RoomError("Unknown move", "bad_message")
        side = self._side(room, player)
        if room.data["ai"][side]:
            raise RoomError("Your side is AI-controlled now", "ai_controlled")
        st = room.data["match"]
        try:
            M.act(st, side, {k: mv.get(k) for k in ("type", "lineup", "tactic", "defender", "attacker") if k in mv})
        except M.MatchError as e:
            raise _code(e)
        self._advance(room, now)

    def tick(self, room: Room, now: float) -> bool:
        if room.state != "playing":
            return False
        d = room.data
        changed = False
        for i, p in enumerate(room.players):             # kopma süresi dolan taraf kalıcı AI
            if not d["ai"][i] and not p.connected and p.disconnected_at is not None and now - p.disconnected_at >= RECONNECT_SECONDS:
                d["ai"][i] = True
                changed = True
        st = d["match"]
        for i in (0, 1):                                  # süresi dolan bekleyen hamle → AI orta bu hamleyi oynar
            if d["dl"][i] is not None and now >= d["dl"][i] and not d["ai"][i] and st["phase"] != "done":
                mv = AI.bot_move(st, i, "medium")
                if mv:
                    M.act(st, i, mv)
                    changed = True
        if changed:
            self._advance(room, now)
        return changed

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        if room.state == "playing" and room.data:
            room.data["ai"][self._side(room, player)] = True
            self._advance(room, now)

    def _pending(self, st: dict) -> set:
        """Şu an hamle bekleyen taraflar."""
        if st["phase"] == "lineup":
            return {i for i in (0, 1) if st["pending"][i] is None}
        if st["phase"] == "matchup" and M._open(st, st["matchup"]["turn"])[0]:
            return {st["matchup"]["turn"]}
        return set()

    def _advance(self, room: Room, now: float) -> None:
        """AI tarafların hamlelerini oyna, bitişi işle, süre sayaçlarını (yalnız YENİ bekleme başlayınca) kur."""
        d = room.data
        st = d["match"]
        guard = 0
        while st["phase"] != "done" and guard < 400:
            moved = False
            for i in (0, 1):
                if d["ai"][i]:
                    mv = AI.bot_move(st, i, "medium")
                    if mv:
                        M.act(st, i, mv)
                        moved = True
                        if st["phase"] == "done":
                            break
            guard += 1
            if not moved:
                break
        if st["phase"] == "done":
            self._finish(room)
            return
        pend = self._pending(st)
        key = [st["quarter"], st["phase"], st["matchup"]["turn"] if st["matchup"] else None, sorted(pend), len(st["moves"])]
        if key != d["key"]:
            # lineup fazında iki taraf eşzamanlı bekler: önce gönderenin hamlesi diğerinin sayacını SIFIRLAMAZ.
            # Eşleşmede her yeni sıra (yeni hamle) taze 30 sn alır.
            same_lineup = d["key"] and d["key"][0] == key[0] and d["key"][1] == "lineup" and key[1] == "lineup"
            d["dl"] = [(d["dl"][i] if same_lineup and d["dl"][i] is not None else now + self.move_seconds)
                       if (i in pend and not d["ai"][i]) else None for i in (0, 1)]
            d["key"] = key
        live = [t for t in d["dl"] if t is not None]
        room.deadline = min(live) if live else None
        room.round_no = st["quarter"]

    def _finish(self, room: Room) -> None:
        st = room.data["match"]
        for i, p in enumerate(room.players):
            p.score = st["score"][i]
        room.data["dl"] = [None, None]
        room.state, room.deadline = "finished", None

    # ── görünüm ──────────────────────────────────────────────────────────────
    def view(self, room: Room, player: Player, now: Optional[float] = None) -> dict:
        d = room.data
        side = self._side(room, player)
        out = M.view(d["match"], side)
        opp = room.players[1 - side]
        out["room"] = {"opponent": {"name": opp.name, "connected": opp.connected}, "ai_controlled": list(d["ai"]),
                       "you_ai": d["ai"][side], "opp_ai": d["ai"][1 - side], "move_seconds": self.move_seconds,
                       "my_deadline": d["dl"][side] is not None, "winner_pid": room.players[d["match"]["winner"]].pid if d["match"]["winner"] is not None else None}
        return out

    # ── kalıcılık: mutlak saat → kalan süre ─────────────────────────────────────
    def dump(self, room: Room, now: float) -> dict:
        d = room.data
        if "match" not in d:
            return d
        return {**d, "dl": [None if t is None else t - now for t in d["dl"]]}

    def load(self, room: Room, data: dict, t0: float) -> None:
        if "match" not in data:
            room.data = data
            return
        room.data = {**data, "dl": [None if x is None else t0 + x for x in data["dl"]]}
