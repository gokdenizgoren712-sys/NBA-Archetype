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
from src.arcade import duel_run as DR
from src.arcade import match as M
from src.arcade.teams import team_identity
from src.arcade.rooms import RECONNECT_SECONDS, Driver, Player, Room, RoomError

GAME = "card-duel"
MOVE_SECONDS = DR.MOVE_SECONDS


def _code(e: Exception) -> RoomError:
    return RoomError(str(e), "bad_move", getattr(e, "ec", None), getattr(e, "params", None))


class DeckLobby(Driver):
    """Lobide deste gönderme/doğrulama + "deck ready" görünümü (özel oda, dereceli ve turnuva sürücüleri ortak kullanır)."""

    def __init__(self, lookup: Callable[[str], Optional[dict]], move_seconds: int = MOVE_SECONDS):
        self.lookup = lookup                    # card_id -> kart dict (testlerde monkeypatch / enjekte)
        self.move_seconds = move_seconds

    # ── lobi ────────────────────────────────────────────────────────────────
    def _decks(self, room: Room) -> dict:
        return room.data.setdefault("decks", {})

    def lobby_action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        v = msg.get("v")
        if not isinstance(v, dict) or v.get("type") != "deck":
            raise RoomError("Send your deck first", "bad_message", "room.send_deck_first")
        ids = v.get("cards")
        if not isinstance(ids, list) or len(ids) != M.DECK_SIZE or not all(isinstance(i, str) and len(i) < 40 for i in ids):
            raise RoomError(f"A deck has {M.DECK_SIZE} cards", "bad_deck", "room.bad_deck_size", {"size": M.DECK_SIZE})
        cards = []
        for cid in ids:
            c = self.lookup(cid)
            if c is None:
                raise RoomError("Unknown card in your deck", "bad_deck", "room.unknown_deck_card")
            cards.append(c)
        try:
            M.validate_deck(cards)
        except M.MatchError as e:
            raise RoomError(str(e), "bad_deck", getattr(e, "ec", None), getattr(e, "params", None))
        self._decks(room)[player.token] = dq.snapshot(cards)      # token anahtarı: pid lobiden ayrılıp gelenle yeniden kullanılabilir      # yalnız motorun kullandığı alanlar (replay için de bu saklanır)
        player.ready = True

    def lobby_view(self, room: Room, player: Player) -> dict:
        d = self._decks(room)
        # yalnız "gönderildi mi" herkese; içerik yalnız kendine (kart id'leri)
        return {"deck_ready": {p.pid: p.token in d for p in room.players},
                "my_deck": [c["id"] for c in d.get(player.token, [])]}



class CardDuelDriver(DeckLobby):
    min_players, max_players = 2, 2

    def can_start(self, room: Room) -> None:
        live = [p for p in room.players if p.connected]
        if len(live) != 2:
            raise RoomError("A card duel needs exactly two players", "exactly_two", "room.exactly_two")
        miss = [p.name for p in live if p.token not in self._decks(room)]
        if miss:
            raise RoomError(f"{', '.join(miss)} still need{'s' if len(miss) == 1 else ''} to pick a deck", "deck_missing", "room.deck_missing", {"names": ", ".join(miss)})

    # ── maç ──────────────────────────────────────────────────────────────────
    def start(self, room: Room, now: float) -> None:
        a, b = room.players[0], room.players[1]
        d = self._decks(room)
        run = DR.new_run(d[a.token], d[b.token], (a.name, b.name))
        for p in room.players:
            p.score = 0
        ranked = room.data.get("ranked")
        room.data = {"decks": d, **run, "saved": False, "rated": False}
        if ranked:
            room.data["ranked"] = ranked
        room.state, room.round_no = "playing", 1
        self._advance(room, now)

    def _side(self, room: Room, player: Player) -> int:
        return next(i for i, p in enumerate(room.players) if p.token == player.token)

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        if room.state != "playing":
            raise RoomError("The duel is over", "not_playing", "room.duel_over")
        mv = msg.get("v")
        if not isinstance(mv, dict) or mv.get("type") not in ("lineup", "assign"):
            raise RoomError("Unknown move", "bad_message", "duel.unknown_move")
        side = self._side(room, player)
        if room.data["ai"][side]:
            raise RoomError("Your side is AI-controlled now", "ai_controlled", "room.ai_controlled")
        try:
            DR.act(room.data, side, mv, now, self.move_seconds)
        except M.MatchError as e:
            raise _code(e)
        self._sync(room)

    def tick(self, room: Room, now: float) -> bool:
        if room.state != "playing":
            return False
        d = room.data
        changed = False
        for i, p in enumerate(room.players):             # kopma süresi dolan taraf kalıcı AI
            if not d["ai"][i] and not p.connected and p.disconnected_at is not None and now - p.disconnected_at >= RECONNECT_SECONDS:
                DR.set_ai(d, i, now, self.move_seconds)
                changed = True
        ch, _ = DR.tick_moves(d, now, self.move_seconds)
        if changed or ch:
            self._sync(room)
        return changed or ch

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        if room.state == "playing" and room.data:
            DR.set_ai(room.data, self._side(room, player), now, self.move_seconds)
            self._sync(room)

    def _advance(self, room: Room, now: float) -> None:
        DR.advance(room.data, now, self.move_seconds)
        self._sync(room)

    def _sync(self, room: Room) -> None:
        """Koşu durumundan oda alanları: sayaç, tur, bitiş."""
        d = room.data
        st = d["match"]
        if st["phase"] == "done":
            for i, p in enumerate(room.players):
                p.score = st["score"][i]
            room.state, room.deadline = "finished", None
            return
        live = [t for t in d["dl"] if t is not None]
        room.deadline = min(live) if live else None
        room.round_no = st["quarter"]

    # ── görünüm ──────────────────────────────────────────────────────────────
    def view(self, room: Room, player: Player, now: Optional[float] = None) -> dict:
        d = room.data
        side = self._side(room, player)
        out = M.view(d["match"], side)
        opp = room.players[1 - side]
        out["room"] = {"opponent": {"name": opp.name, "connected": opp.connected, "team": team_identity(f"online:{opp.name}")}, "ai_controlled": list(d["ai"]),
                       "you_ai": d["ai"][side], "opp_ai": d["ai"][1 - side], "move_seconds": self.move_seconds,
                       "my_deadline": d["dl"][side] is not None, "winner_pid": room.players[d["match"]["winner"]].pid if d["match"]["winner"] is not None else None,
                       "ranked": bool(d.get("ranked")), "rating": (d.get("rating") or {}).get(player.pid)}
        return out

    # ── kalıcılık: mutlak saat → kalan süre ─────────────────────────────────────
    def dump(self, room: Room, now: float) -> dict:
        d = room.data
        if "match" not in d:
            return d
        return {**d, "dl": DR.dump(d, now)["dl"]}

    def load(self, room: Room, data: dict, t0: float) -> None:
        if "match" not in data:
            room.data = data
            return
        room.data = {**data, "dl": DR.load(data, t0)["dl"]}
