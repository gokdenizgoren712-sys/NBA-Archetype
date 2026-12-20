# -*- coding: utf-8 -*-
"""Games çok oyunculu oda altyapısı (M0) — saf Python, ağ yok: durum makinesi + oda yöneticisi.

Sunucu-otoriter: istemci yalnızca niyet gönderir (ready/start/action); durumu, süreleri, skoru HEP sunucu tutar.
Durum akışı: lobby → playing → round_reveal → finished (oyun sürücüsü playing ↔ round_reveal arasında döner).

Gizlilik: istemciye giden her görünüm `view(room, token)` ile OYUNCUYA ÖZEL üretilir — sürücü, henüz açılmamış bilgiyi
(rakibin gizli seçimi, cevap) o oyuncuya hiç koymaz. Token (oyuncunun kimliği) başkasına asla gitmez; herkese açık kimlik "pid".

Zaman: `Manager.clock` (varsayılan time.monotonic) enjekte edilebilir → testler süreyi ileri sarar. Gerçek zamanlı
döngü (api/arcade_rooms.py) yalnızca `tick()` çağırır ve değişen odaları yayınlar.

Sınırlar: oda başı 2–4 oyuncu, toplam oda tavanı, 30 dk boşta temizlik, 60 sn yeniden bağlanma süresi (aynı token ile),
ev sahibi (host) ayrılırsa/düşerse sıradaki bağlı oyuncuya devir, token başına mesaj hız sınırı.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

STATES = ("lobby", "playing", "round_reveal", "finished")
MIN_PLAYERS, MAX_PLAYERS = 2, 4
MAX_ROOMS = 300
IDLE_SECONDS = 30 * 60
RECONNECT_SECONDS = 60
FINISHED_KEEP_SECONDS = 10 * 60
MSG_BURST, MSG_WINDOW = 30, 10.0          # token başına 10 sn'de en çok 30 mesaj
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 0/O ve 1/I karışmasın
CODE_LEN = 5
NICK_RE = re.compile(r"[^0-9A-Za-zÀ-ɏ _.\-]")

# M1+ burada kayıtlı sürücülerle gelir; oda oluşturma bilinen oyun adlarını kabul eder, başlatma sürücü ister.
STALE_SECONDS = 15.0         # kalp atışı (ping) atan istemci bu kadar sessiz kalırsa "bağlantısız" görünür (TCP kopmasını beklemeden)
RESTORE_GRACE = 240          # yeniden başlatma sonrası: istemcilerin dönmesi için boşta-temizlik payı (sn)
RESTORE_MIN_LEFT = 20.0      # geri yüklenen oyunda süreli turun en az kalan süresi (kesinti oyuncuya yazılmasın)
RESTORE_MAX_AGE = 30 * 60    # bundan eski kayıt geri yüklenmez (sn, duvar saati)
ROOM_GAMES = ("chemistry-draft", "hl-race", "daily-duel", "deal-showdown", "card-duel", "card-duel-cup", "franchise-league")
GATES: dict = {}          # oyun → () -> bool; kapalıysa o oda oyunu kurulamaz/geri yüklenmez (ör. franchise-league: FRANCHISE_ENABLED bayrağı)


def _np_scalar(o):
    """numpy/pandas skaleri → Python; değilse None."""
    item = getattr(o, "item", None)
    if callable(item) and type(o).__module__.startswith(("numpy", "pandas")):
        try:
            return True, item()
        except Exception:
            return False, None
    return False, None


def enc(o):
    """Oda verisini JSON'a çevir: tuple/set/int-anahtarlı dict ve numpy skalerleri bilgi kaybetmeden etiketlenir."""
    if o is None or isinstance(o, (bool, int, float, str)):
        return o
    ok, v = _np_scalar(o)
    if ok:
        return enc(v)
    if isinstance(o, dict):
        if all(isinstance(k, str) for k in o) and "$" not in o:
            return {k: enc(v) for k, v in o.items()}
        return {"$": "d", "v": [[enc(k), enc(v)] for k, v in o.items()]}
    if isinstance(o, tuple):
        return {"$": "t", "v": [enc(x) for x in o]}
    if isinstance(o, (set, frozenset)):
        return {"$": "s", "v": [enc(x) for x in sorted(o, key=repr)]}
    if isinstance(o, list):
        return [enc(x) for x in o]
    raise TypeError(f"Oda verisi serileştirilemez: {type(o).__name__}")


def dec(o):
    if isinstance(o, list):
        return [dec(x) for x in o]
    if isinstance(o, dict):
        tag = o.get("$")
        if tag == "d":
            return {dec(k): dec(v) for k, v in o["v"]}
        if tag == "t":
            return tuple(dec(x) for x in o["v"])
        if tag == "s":
            return {dec(x) for x in o["v"]}
        return {k: dec(v) for k, v in o.items()}
    return o


class RoomError(Exception):
    """İstemciye gösterilebilir kural hatası. `code` makine-okur, `args[0]` metin."""

    def __init__(self, message: str, code: str = "bad_request", ec: str | None = None, params: dict | None = None):
        super().__init__(message)
        self.code = code
        self.ec = ec                  # API hata kodu (api/error_codes.json); yoksa istemci metne düşer
        self.params = params or {}


@dataclass
class Player:
    token: str
    pid: str
    name: str
    user_id: Optional[int] = None
    ready: bool = False
    connected: bool = False
    disconnected_at: Optional[float] = None
    score: float = 0
    stamps: list = field(default_factory=list)      # hız sınırı için son mesaj zamanları
    last_seen: float = 0.0                          # son mesaj/bağlanma zamanı (clock)
    hb: bool = False                                # istemci kalp atışı (ping) gönderiyor mu — yalnız o zaman bayatlama sayılır


@dataclass
class Room:
    code: str
    game: str
    created: float
    players: list = field(default_factory=list)      # Player, katılım sırası
    host_token: str = ""
    state: str = "lobby"
    rev: int = 0
    round_no: int = 0
    deadline: Optional[float] = None                 # sunucu saatiyle (clock) bitiş
    data: dict = field(default_factory=dict)         # sürücüye ait SUNUCU-İÇİ durum (istemciye doğrudan gitmez)
    last_activity: float = 0.0
    finished_at: Optional[float] = None

    def by_token(self, token: str) -> Optional[Player]:
        return next((p for p in self.players if p.token == token), None)

    def host(self) -> Optional[Player]:
        return self.by_token(self.host_token)


class Driver:
    """Oyun sürücüsü arayüzü (M1-M4 bunu uygular). Hepsi senkron ve deterministik; zamanı `now` ile alır."""

    min_players = MIN_PLAYERS
    max_players = MAX_PLAYERS

    def start(self, room: Room, now: float) -> None:        # state='playing' yapar, room.data/deadline kurar
        raise NotImplementedError

    def action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        raise RoomError("This game takes no actions", "no_actions", "room.no_actions")

    def tick(self, room: Room, now: float) -> bool:           # süre dolumu vb.; durum değiştiyse True
        return False

    def view(self, room: Room, player: Player) -> dict:       # OYUNCUYA ÖZEL, gizli veri yok
        return {}

    def on_leave(self, room: Room, player: Player, now: float) -> None:
        pass

    # Lobi kancaları (isteğe bağlı; varsayılan davranış eskisiyle aynı): lobide oyuncu verisi (ör. deste) gönderme,
    # başlamadan önce kadro/veri doğrulaması, lobide oyuncuya özel görünüm.
    def lobby_action(self, room: Room, player: Player, msg: dict, now: float) -> None:
        raise RoomError("No game in progress", "not_playing", "room.not_playing")

    def can_start(self, room: Room) -> None:                  # başlatmayı reddetmek için RoomError fırlat
        return None

    def lobby_view(self, room: Room, player: Player) -> dict:
        return {}

    # Kalıcılık: sunucu yeniden başlayınca oda geri gelsin. Varsayılan `room.data` olduğu gibi (enc/dec ile) saklanır;
    # mutlak saat değeri tutan ya da yeniden üretilebilen büyük/serileştirilemeyen alanı olan sürücü ezer.
    def dump(self, room: Room, now: float) -> dict:
        return room.data

    def load(self, room: Room, data: dict, t0: float) -> None:    # t0 = "dump anı"nın şimdiki saatteki karşılığı
        room.data = data


DRIVERS: dict[str, Driver] = {}


def clean_nick(raw: str, fallback: str = "Guest") -> str:
    n = NICK_RE.sub("", (raw or "")).strip()
    n = re.sub(r"\s+", " ", n)[:16].strip()
    return n if len(n) >= 2 else fallback


class Manager:
    def __init__(self, clock: Callable[[], float] = time.monotonic, drivers: Optional[dict] = None):
        self.clock = clock
        self.rooms: dict[str, Room] = {}
        self.drivers = DRIVERS if drivers is None else drivers
        self.removed: set[str] = set()        # kalıcı kaydı silinecek oda kodları (api katmanı okuyup boşaltır)

    # ── Oda yaşam döngüsü ──────────────────────────────────────────────────

    def _new_code(self) -> str:
        for _ in range(50):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
            if code not in self.rooms:
                return code
        raise RoomError("Could not allocate a room code", "busy", "room.busy")

    def _unique_name(self, room: Room, name: str) -> str:
        taken = {p.name.lower() for p in room.players}
        if name.lower() not in taken:
            return name
        for i in range(2, 10):
            cand = f"{name[:13]} {i}"
            if cand.lower() not in taken:
                return cand
        return f"{name[:10]}{secrets.randbelow(900) + 100}"

    def _add_player(self, room: Room, name: str, user_id: Optional[int]) -> Player:
        pid = f"p{len(room.players) + 1}"
        while any(p.pid == pid for p in room.players):
            pid = f"p{secrets.randbelow(9000) + 100}"
        p = Player(token=secrets.token_urlsafe(18), pid=pid, name=self._unique_name(room, clean_nick(name)), user_id=user_id)
        room.players.append(p)
        return p

    def create(self, game: str, nickname: str, user_id: Optional[int] = None) -> tuple[Room, Player]:
        if game not in ROOM_GAMES:
            raise RoomError(f"Unknown game '{game}'", "unknown_game", "arcade.unknown_game", {"game": game})
        if game in GATES and not GATES[game]():
            raise RoomError(f"Unknown game '{game}'", "unknown_game", "arcade.unknown_game", {"game": game})               # bayrak kapalı: varlığı sızdırılmaz
        self.sweep()
        if len(self.rooms) >= MAX_ROOMS:
            raise RoomError("The server is full right now — try again in a few minutes", "server_full", "room.server_full")
        now = self.clock()
        room = Room(code=self._new_code(), game=game, created=now, last_activity=now)
        host = self._add_player(room, nickname, user_id)
        room.host_token = host.token
        self.rooms[room.code] = room
        return room, host

    def join(self, code: str, nickname: str, user_id: Optional[int] = None) -> tuple[Room, Player]:
        room = self.get(code)
        driver = self.drivers.get(room.game)
        cap = min(MAX_PLAYERS, driver.max_players if driver else MAX_PLAYERS)
        if room.state != "lobby":
            raise RoomError("This game already started", "already_started", "room.already_started")
        if len(room.players) >= cap:
            raise RoomError("This room is full", "room_full", "room.room_full")
        p = self._add_player(room, nickname, user_id)
        self._touch(room)
        room.rev += 1
        return room, p

    def get(self, code: str) -> Room:
        room = self.rooms.get((code or "").strip().upper())
        if not room:
            raise RoomError("Room not found or expired", "not_found", "room.not_found")
        return room

    def authenticate(self, code: str, token: str) -> tuple[Room, Player]:
        room = self.get(code)
        p = room.by_token(token or "")
        if not p:
            raise RoomError("Invalid or expired player token", "bad_token", "room.bad_token")
        return room, p

    def _touch(self, room: Room) -> None:
        room.last_activity = self.clock()

    # ── Bağlantı durumu ────────────────────────────────────────────────────

    def set_connected(self, room: Room, player: Player, connected: bool) -> None:
        now = self.clock()
        player.connected = connected
        player.disconnected_at = None if connected else now
        if connected:
            player.last_seen = now
        self._touch(room)
        room.rev += 1
        if connected and not (room.host() and room.host().connected):
            self._elect_host(room)

    def _elect_host(self, room: Room) -> None:
        cur = room.host()
        if cur and cur.connected:
            return
        nxt = next((p for p in room.players if p.connected), None)
        if nxt and nxt.token != room.host_token:
            room.host_token = nxt.token
            room.rev += 1

    def leave(self, room: Room, player: Player) -> None:
        """Kasıtlı ayrılma: lobide oyuncu silinir; oyundaki oyuncu bağlantısız (yeniden bağlanamaz) işaretlenir."""
        now = self.clock()
        driver = self.drivers.get(room.game)
        if room.state == "lobby":
            room.players = [p for p in room.players if p.token != player.token]
        else:
            player.connected = False
            player.disconnected_at = now - RECONNECT_SECONDS - 1     # süre dolmuş say: hemen düşmüş
        if driver and room.state != "lobby":
            driver.on_leave(room, player, now)
        if room.host_token == player.token:
            room.host_token = ""
            self._elect_host(room)
        room.rev += 1
        self._touch(room)
        if not room.players:
            self.rooms.pop(room.code, None)
            self.removed.add(room.code)

    # ── Mesajlar ───────────────────────────────────────────────────────────

    def _rate_ok(self, player: Player) -> bool:
        now = self.clock()
        player.stamps = [t for t in player.stamps if now - t < MSG_WINDOW]
        if len(player.stamps) >= MSG_BURST:
            return False
        player.stamps.append(now)
        return True

    def handle(self, room: Room, player: Player, msg: dict) -> None:
        """İstemci mesajı → durum değişikliği. Kural ihlali RoomError."""
        if not isinstance(msg, dict) or not isinstance(msg.get("t"), str):
            raise RoomError("Malformed message", "bad_message", "room.bad_message")
        if not self._rate_ok(player):
            raise RoomError("Slow down — too many messages", "rate_limited", "room.rate_limited")
        t = msg["t"]
        now = self.clock()
        self._touch(room)
        player.last_seen = now
        if t == "ping":
            player.hb = True
            return
        if t == "ready":
            if room.state != "lobby":
                raise RoomError("The game already started", "already_started")
            player.ready = bool(msg.get("v", True))
            room.rev += 1
        elif t == "start":
            self._start(room, player, now)
        elif t == "leave":
            self.leave(room, player)
        elif t == "action":
            driver = self.drivers.get(room.game)
            if room.state == "lobby" and driver:
                driver.lobby_action(room, player, msg, now)      # lobi eylemi (varsayılan: reddet)
                room.rev += 1
                return
            if room.state not in ("playing", "round_reveal"):
                raise RoomError("No game in progress", "not_playing", "room.not_playing")
            if not driver:
                raise RoomError("This game is not available yet", "not_available", "room.not_available")
            before = (room.state, room.round_no)
            driver.action(room, player, msg, now)
            room.rev += 1
            if before != (room.state, room.round_no):
                self._after_state_change(room, now)
        else:
            raise RoomError(f"Unknown message type '{t}'", "bad_message")

    def _start(self, room: Room, player: Player, now: float) -> None:
        if player.token != room.host_token:
            raise RoomError("Only the host can start the game", "not_host", "room.not_host")
        if room.state != "lobby":
            raise RoomError("The game already started", "already_started")
        driver = self.drivers.get(room.game)
        if not driver:
            raise RoomError("This game is not available yet", "not_available", "room.not_available")
        live = [p for p in room.players if p.connected]
        if len(live) < max(MIN_PLAYERS, driver.min_players):
            raise RoomError(f"Need at least {max(MIN_PLAYERS, driver.min_players)} players", "not_enough_players", "room.not_enough_players", {"min": max(MIN_PLAYERS, driver.min_players)})
        if any(not p.ready for p in live if p.token != room.host_token):
            raise RoomError("Everyone has to be ready", "not_ready", "room.not_ready")
        driver.can_start(room)                    # sürücü reddedebilir (ör. eksik deste); durum henüz değişmedi
        room.players = live                       # bağlantısızlar lobiden düşer (oyun başlarken sabit kadro)
        room.state, room.round_no, room.deadline = "playing", 1, None
        driver.start(room, now)
        room.rev += 1
        self._after_state_change(room, now)

    def _after_state_change(self, room: Room, now: float) -> None:
        if room.state == "finished" and room.finished_at is None:
            room.finished_at = now

    # ── Zaman ──────────────────────────────────────────────────────────────

    def tick(self) -> set[str]:
        """Süre dolumları, yeniden bağlanma süresi, ev sahibi devri, boşta temizlik. Değişen oda kodlarını döner."""
        now = self.clock()
        changed: set[str] = set()
        for code, room in list(self.rooms.items()):
            driver = self.drivers.get(room.game)
            if room.state in ("playing", "round_reveal") and driver:
                before = (room.state, room.round_no, room.rev)
                if driver.tick(room, now):
                    room.rev += 1
                    self._after_state_change(room, now)
                if before != (room.state, room.round_no, room.rev):
                    changed.add(code)
            for p in room.players:                    # sessiz kalan (kalp atışı kesilen) oyuncu: kopmayı beklemeden bağlantısız
                if p.connected and p.hb and now - p.last_seen > STALE_SECONDS:
                    self.set_connected(room, p, False)
                    changed.add(code)
            host = room.host()
            if host and not host.connected and host.disconnected_at is not None and now - host.disconnected_at >= 3:
                before_host = room.host_token
                self._elect_host(room)
                if room.host_token != before_host:
                    changed.add(code)
            if room.state == "lobby":
                gone = [p for p in room.players if not p.connected and p.disconnected_at is not None
                        and now - p.disconnected_at >= RECONNECT_SECONDS]
                if gone:
                    room.players = [p for p in room.players if p not in gone]
                    room.rev += 1
                    changed.add(code)
                    self._elect_host(room)
        self.sweep()
        return changed

    def sweep(self) -> list[str]:
        """Boşta (IDLE_SECONDS), bitmiş (FINISHED_KEEP_SECONDS) veya boşalmış odaları kaldır."""
        now = self.clock()
        dead = []
        for code, room in list(self.rooms.items()):
            idle = now - room.last_activity
            if (not room.players or idle >= IDLE_SECONDS
                    or (room.finished_at is not None and now - room.finished_at >= FINISHED_KEEP_SECONDS)
                    or (not any(p.connected for p in room.players) and idle >= RECONNECT_SECONDS * 2)):
                dead.append(code)
                self.rooms.pop(code, None)
                self.removed.add(code)
        return dead

    # ── Görünüm / kalıcılık ────────────────────────────────────────────────

    def view(self, room: Room, player: Player) -> dict:
        """Bu oyuncuya özel görünüm. Token'lar ve sürücünün gizli durumu YOK."""
        driver = self.drivers.get(room.game)
        left = None if room.deadline is None else max(0, int(round((room.deadline - self.clock()) * 1000)))
        return {
            "code": room.code, "game": room.game, "state": room.state, "rev": room.rev, "round": room.round_no,
            "you": player.pid, "is_host": player.token == room.host_token, "ms_left": left,
            "min_players": max(MIN_PLAYERS, driver.min_players if driver else MIN_PLAYERS),
            "max_players": min(MAX_PLAYERS, driver.max_players if driver else MAX_PLAYERS),
            "available": driver is not None,
            "players": [{"pid": p.pid, "name": p.name, "ready": p.ready or p.token == room.host_token,
                         "connected": p.connected, "host": p.token == room.host_token, "score": p.score} for p in room.players],
            "game_view": (driver.view(room, player) if room.state != "lobby" else driver.lobby_view(room, player)) if driver else {},
        }

    def snapshot(self, room: Room) -> dict:
        """arcade_rooms satırı: yalnız herkese açık özet (token ve gizli sürücü verisi YOK)."""
        return {"code": room.code, "game": room.game, "state": room.state, "players": len(room.players),
                "round": room.round_no, "data": json.dumps({"names": [p.name for p in room.players],
                                                            "scores": [p.score for p in room.players]})}


    # ── Yeniden başlatma kurtarma ──────────────────────────────────────────

    def dump_room(self, room: Room) -> dict:
        """Odanın TAM durumu (token'lar ve gizli sürücü verisi DAHİL) — yalnız sunucu içi depo için, istemciye ASLA gitmez.
        Süreler monotonic saate bağlı olmasın diye göreli yazılır."""
        now = self.clock()
        driver = self.drivers.get(room.game)
        data = driver.dump(room, now) if driver else room.data
        return {"v": 1, "code": room.code, "game": room.game, "state": room.state, "rev": room.rev, "round_no": room.round_no,
                "host_token": room.host_token,
                "deadline_in": None if room.deadline is None else room.deadline - now,
                "players": [{"token": p.token, "pid": p.pid, "name": p.name, "user_id": p.user_id,
                             "ready": p.ready, "score": p.score} for p in room.players],
                "data": enc(data)}

    def restore_room(self, blob: dict, elapsed: float = 0.0) -> Optional[Room]:
        """Kayıttan oda kur. `elapsed` = kayıttan bu yana geçen duvar saati (sn). Oyuncular bağlantısız başlar; aynı token ile
        WebSocket'e dönünce tahta geri gelir. Geri yüklenemeyen oda (bozuk/uyumsuz kayıt) None döner."""
        try:
            if blob.get("v") != 1 or blob["game"] not in ROOM_GAMES or blob["state"] not in STATES or (blob["game"] in GATES and not GATES[blob["game"]]()):
                return None
            if elapsed > RESTORE_MAX_AGE or blob["code"] in self.rooms:
                return None
            now = self.clock()
            t0 = now - max(0.0, elapsed)
            room = Room(code=blob["code"], game=blob["game"], created=now, state=blob["state"], rev=int(blob["rev"]) + 1,
                        round_no=int(blob["round_no"]), host_token=blob["host_token"], last_activity=now + RESTORE_GRACE)
            for pd_ in blob["players"]:
                room.players.append(Player(token=pd_["token"], pid=pd_["pid"], name=pd_["name"], user_id=pd_["user_id"],
                                           ready=bool(pd_["ready"]), connected=False, disconnected_at=now, score=pd_["score"]))
            if blob.get("deadline_in") is not None:
                room.deadline = t0 + float(blob["deadline_in"])
                if room.state in ("playing", "round_reveal"):
                    room.deadline = max(room.deadline, now + RESTORE_MIN_LEFT)
            if room.state == "finished":
                room.finished_at = now
            driver = self.drivers.get(room.game)
            data = dec(blob.get("data") or {})
            if driver:
                driver.load(room, data, t0)
            else:
                room.data = data
            if room.state in ("playing", "round_reveal") and not driver:
                return None
            self.rooms[room.code] = room
            return room
        except Exception:
            return None
