# -*- coding: utf-8 -*-
"""Yahoo Fantasy Sports API (OAuth 2.0, fspt-r) — saf mantık: PKCE/state, token şifreleme, Yahoo JSON ayrıştırma, fa_* eşleme yardımcıları.
DB / HTTP / FastAPI yok (api/fantasy_yahoo.py onları getirir) → testler sahte yanıtlarla çalışır.

Yahoo JSON şekli (format=json) tuhaf: koleksiyonlar {"0": {...}, "1": {...}, "count": N}; bir kaynak "alan sözlüklerinin listesi"dir
([{"team_key": ..}, {"name": ..}, ...]) ve alt kaynaklar o listenin yanındaki ayrı öğelerde gelir. `flat()` bunları düzleştirir.
Şekiller belgeden/bilgiden yazıldı; CANLI doğrulanmadı (bulut ortamından Yahoo'ya erişim yok) — bkz. changelogs/fantasy.md.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import urlencode

AUTH_URL = "https://api.login.yahoo.com/oauth2/request_auth"
TOKEN_URL = "https://api.login.yahoo.com/oauth2/get_token"
API_BASE = "https://fantasysports.yahooapis.com/fantasy/v2/"
SCOPE = "fspt-r"
DEFAULT_REDIRECT_URI = "https://primaryarch.net/api/fantasy/yahoo/callback"
STATE_TTL = 600                       # 10 dk


class YahooError(Exception):
    """Yahoo ya da bağlantı hatası — mesaj kullanıcıya gösterilebilir (token/kod içermez)."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


# ── PKCE / state ────────────────────────────────────────────────────────────

def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def new_pkce() -> tuple[str, str]:
    """→ (verifier, S256 challenge). Verifier 43-128 karakter (RFC 7636)."""
    verifier = _b64u(secrets.token_bytes(48))
    return verifier, _b64u(hashlib.sha256(verifier.encode("ascii")).digest())


def sign_state(secret: str, nonce: str, user_id: int, now: float | None = None) -> str:
    exp = int((now or time.time()) + STATE_TTL)
    body = f"{nonce}.{int(user_id)}.{exp}"
    mac = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64u(mac)}"


def verify_state(secret: str, state: str, now: float | None = None) -> tuple[str, int]:
    """→ (nonce, user_id). Bozuk / imza yanlış / süresi dolmuş → YahooError."""
    try:
        nonce, uid, exp, sig = state.split(".")
        body = f"{nonce}.{uid}.{exp}"
        want = _b64u(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, want):
            raise ValueError
        if int(exp) < (now or time.time()):
            raise YahooError("The Yahoo sign-in took too long. Please start again.")
        return nonce, int(uid)
    except YahooError:
        raise
    except Exception:  # noqa: BLE001
        raise YahooError("Invalid sign-in state. Please start again.")


YAHOO_LANG = {"en": "en-us", "tr": "tr-tr"}


def authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str, lang: str = "en") -> str:
    """lang: "en" | "tr" → Yahoo `language` (en-us | tr-tr); bilinmeyen → en-us."""
    return AUTH_URL + "?" + urlencode({"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
                                       "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
                                       "language": YAHOO_LANG.get((lang or "en").lower()[:2], "en-us")})


# ── Token şifreleme (Fernet; anahtar sunucu sırrından türetilir) ───────────

def _fernet(secret: str):
    from cryptography.fernet import Fernet
    key = base64.urlsafe_b64encode(hashlib.sha256(("yahoo-token-v1:" + secret).encode()).digest())
    return Fernet(key)


def encrypt(secret: str, plain: str) -> str:
    return _fernet(secret).encrypt(plain.encode()).decode("ascii")


def decrypt(secret: str, token: str) -> str:
    from cryptography.fernet import InvalidToken
    try:
        return _fernet(secret).decrypt(token.encode()).decode()
    except InvalidToken:
        raise YahooError("Saved Yahoo connection can't be read anymore. Please reconnect Yahoo.")


def parse_token_response(j: dict, now: float | None = None) -> dict:
    if not isinstance(j, dict) or not j.get("access_token"):
        raise YahooError("Yahoo did not return an access token.")
    return {"access": j["access_token"], "refresh": j.get("refresh_token"), "guid": j.get("xoauth_yahoo_guid"),
            "expires_at": int((now or time.time()) + int(j.get("expires_in", 3600)))}


# ── Yahoo JSON düzleştirme ──────────────────────────────────────────────────

def flat(node):
    """Yahoo'nun liste/sayısal-anahtar karmaşasını düzleştirir.
    list(dict'ler) → birleşik dict; sayısal anahtarlı dict ("0","1",…,"count") → liste; karışık dict → {anahtar: değer, "_": [sayısal öğeler]}."""
    if isinstance(node, list):
        if node and all(isinstance(x, (dict, list)) for x in node):
            out: dict = {}
            for x in node:
                f = flat(x)
                if isinstance(f, dict):
                    out.update(f)
                elif isinstance(f, list):
                    out.setdefault("_", []).extend(f)
            return out
        return [flat(x) for x in node]
    if isinstance(node, dict):
        digits = sorted((k for k in node if str(k).isdigit()), key=int)
        rest = {k: v for k, v in node.items() if not str(k).isdigit() and k != "count"}
        if digits and not rest:
            return [flat(node[k]) for k in digits]
        out = {k: flat(v) for k, v in rest.items()}
        if digits:
            out["_"] = [flat(node[k]) for k in digits]
        return out
    return node


def walk(node, key):
    """Ağaçta `key` anahtarının her değerini (ham) sırayla üret."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            yield from walk(v, key)
    elif isinstance(node, list):
        for x in node:
            yield from walk(x, key)


def _content(raw: dict) -> dict:
    fc = raw.get("fantasy_content") if isinstance(raw, dict) else None
    if not isinstance(fc, dict):
        raise YahooError("Unexpected Yahoo response.")
    return fc


def parse_leagues(raw: dict) -> list[dict]:
    """users/games/leagues yanıtı → [{league_key, name, num_teams, scoring_type, current_week, season}]."""
    out = []
    for lg in walk(_content(raw), "league"):
        f = flat(lg)
        if isinstance(f, dict) and f.get("league_key"):
            out.append({"league_key": str(f["league_key"]), "name": str(f.get("name", "")), "num_teams": int(f.get("num_teams") or 0),
                        "scoring_type": str(f.get("scoring_type", "")), "current_week": int(f.get("current_week") or 0) or None,
                        "season": str(f.get("season", ""))})
    return out


def _first(raw, key, default=None):
    return next(walk(raw, key), default)


def parse_guid(raw: dict) -> str | None:
    """users;use_login=1 yanıtındaki kullanıcı guid'i (get_token'daki xoauth_yahoo_guid "deprecated" → yedek kaynak)."""
    for u in walk(_content(raw), "user"):
        f = flat(u)
        if isinstance(f, dict) and f.get("guid"):
            return str(f["guid"])
    return None


def parse_settings(raw: dict) -> dict:
    """league/{key}/settings → {scoring_type, categories:[display_name], modifiers:{display_name: değer}, num_teams, current_week}.
    Liste öğeleri düzleştirmede birleşip kaybolmasın diye stat listeleri HAM ağaçtan okunur."""
    lg = _content(raw).get("league")
    ids, cats, mods = {}, [], {}
    for s in walk(_first(lg, "stat_categories"), "stat"):
        f = flat(s)
        if isinstance(f, dict) and f.get("stat_id") is not None:
            ids[str(f["stat_id"])] = str(f.get("display_name") or f.get("name") or f["stat_id"])
            if str(f.get("is_only_display_stat", "0")) != "1":
                cats.append(ids[str(f["stat_id"])])
    for s in walk(_first(lg, "stat_modifiers"), "stat"):
        f = flat(s)
        if isinstance(f, dict) and f.get("stat_id") is not None:
            try:
                mods[ids.get(str(f["stat_id"]), str(f["stat_id"]))] = float(f.get("value"))
            except (TypeError, ValueError):
                pass
    num = lambda k: int(_first(lg, k) or 0)  # noqa: E731
    return {"scoring_type": str(_first(lg, "scoring_type") or ""), "categories": cats, "modifiers": mods,
            "num_teams": num("num_teams"), "current_week": num("current_week") or None}


NINE_CAT = {"FG%", "FT%", "3PTM", "PTS", "REB", "AST", "ST", "BLK", "TO"}


def our_scoring(settings: dict) -> tuple[str, str | None]:
    """Yahoo ayarı → bizim `scoring` metni (candidates.format_key okur) + uyarı (özel puanlamada)."""
    t = (settings.get("scoring_type") or "").lower()
    cats = {c.upper() for c in settings.get("categories", [])}
    if t in ("headpoint", "point") or (settings.get("modifiers") and not cats):
        return "points", None
    if t == "roto":
        return "roto", None if cats == NINE_CAT else "Custom roto categories — valued as the standard 9-cat roto format."
    if cats == NINE_CAT:
        return "9-cat", None
    if cats == NINE_CAT - {"TO"}:
        return "8-cat", None
    return "9-cat", "Custom scoring categories — valued as the standard 9-cat format."


def parse_teams_with_rosters(raw: dict) -> list[dict]:
    """league/{key}/teams/roster → [{team_key, name, is_mine, players:[{player_key, name, team, pos}]}]."""
    out = []
    lg = _content(raw).get("league")
    teams_raw = next((v for v in walk(lg, "teams")), None)
    if teams_raw is None:
        return out
    items = [teams_raw[k] for k in sorted((k for k in teams_raw if str(k).isdigit()), key=int)] if isinstance(teams_raw, dict) else []
    for it in items:
        t = it.get("team") if isinstance(it, dict) else None
        if not t:
            continue
        meta = flat(t[0]) if isinstance(t, list) and t else flat(t)
        mine = any(str(v) == "1" for v in walk(t, "is_current_login"))
        players = []
        for p in walk(t, "player"):
            f = flat(p)
            nm = f.get("name") if isinstance(f, dict) else None
            full = nm.get("full") if isinstance(nm, dict) else (nm if isinstance(nm, str) else None)
            if full:
                players.append({"player_key": str(f.get("player_key", "")), "name": str(full), "team": str(f.get("editorial_team_abbr", "")),
                                "pos": str(f.get("display_position", ""))})
        out.append({"team_key": str(meta.get("team_key", "")), "name": str(meta.get("name", "")), "is_mine": mine, "players": players})
    return out


def parse_percent_owned(raw: dict) -> dict[str, float]:
    """players;player_keys=…/percent_owned → {player_key: yüzde}."""
    out = {}
    for p in walk(_content(raw), "player"):
        f = flat(p)
        po = f.get("percent_owned") if isinstance(f, dict) else None
        v = po.get("value") if isinstance(po, dict) else None
        if f.get("player_key") and v is not None:
            try:
                out[str(f["player_key"])] = float(v)
            except (TypeError, ValueError):
                pass
    return out


def parse_matchup(raw: dict, my_team_key: str | None) -> dict | None:
    """league/{key}/scoreboard;week=N → benim matchup'ım {week, status, me:{name,points}, opponent:{name,points}} (yoksa ilk matchup)."""
    found = []
    for m in walk(_content(raw), "matchup"):
        f = flat(m)
        teams = f.get("teams") if isinstance(f, dict) else None
        if teams is None and isinstance(f, dict):                      # matchup {"0": {"teams": ...}, "week": ...} → "_" içinde
            teams = next((x["teams"] for x in f.get("_", []) if isinstance(x, dict) and "teams" in x), None)
        if not isinstance(teams, list) or len(teams) < 2:
            continue
        row = []
        for t in teams:
            td = t.get("team") if isinstance(t, dict) else t
            d = flat(td) if td is not None else {}
            pts = d.get("team_points", {}).get("total") if isinstance(d.get("team_points"), dict) else None
            row.append({"team_key": str(d.get("team_key", "")), "name": str(d.get("name", "")), "points": pts})
        found.append({"week": f.get("week"), "status": f.get("status"), "teams": row[:2]})
    if not found:
        return None
    pick = next((m for m in found if my_team_key and any(t["team_key"] == my_team_key for t in m["teams"])), found[0])
    a, b = pick["teams"]
    me, opp = (a, b) if (not my_team_key or a["team_key"] == my_team_key) else (b, a)
    num = lambda v: float(v) if v not in (None, "") else None  # noqa: E731
    return {"week": pick["week"], "status": pick["status"], "me": {"name": me["name"], "points": num(me["points"])},
            "opponent": {"name": opp["name"], "points": num(opp["points"])}}


def parse_transactions(raw: dict, limit: int = 15) -> list[dict]:
    """league/{key}/transactions → son hareketler [{type, time, moves:[{player, move, team}]}]."""
    out = []
    for tr in walk(_content(raw), "transaction"):
        if not isinstance(tr, list) or not tr:
            continue
        meta = flat(tr[0])
        moves = []
        for p in walk(tr[1:], "player"):
            f = flat(p)
            nm = f.get("name") if isinstance(f, dict) else None
            full = nm.get("full") if isinstance(nm, dict) else None
            td = f.get("transaction_data") if isinstance(f, dict) else None
            td = td if isinstance(td, dict) else {}
            if full:
                moves.append({"player": str(full), "move": str(td.get("type", meta.get("type", ""))),
                              "team": str(td.get("destination_team_name") or td.get("source_team_name") or "")})
        out.append({"type": str(meta.get("type", "")), "time": int(meta.get("timestamp") or 0), "moves": moves})
    out.sort(key=lambda t: -t["time"])
    return out[:limit]


def current_nba_season_year(season: str = "2026-27") -> str:
    """Yahoo NBA sezonu = sezonun BAŞLANGIÇ yılı ('2026-27' → '2026')."""
    return season[:4]


def shape_hint(node, depth: int = 5, width: int = 6):
    """Yanıtın YALNIZ anahtar yapısı (değerler yok) — ayrıştırma başarısız olunca loga yazılır; Yahoo şekli belgeden farklıysa canlıda teşhis için."""
    if depth <= 0:
        return "…"
    if isinstance(node, dict):
        return {str(k): shape_hint(v, depth - 1, width) for k, v in list(node.items())[:width]}
    if isinstance(node, list):
        return [shape_hint(v, depth - 1, width) for v in node[:3]] + (["…"] if len(node) > 3 else [])
    return type(node).__name__
