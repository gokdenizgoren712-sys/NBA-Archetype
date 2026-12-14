# -*- coding: utf-8 -*-
"""Yahoo Fantasy bağlantısı — /api/fantasy/yahoo/*  (mantık: src/fantasy_assistant/yahoo.py).

Sitenin GİRİŞ yöntemi DEĞİL: mevcut hesaba bağlanan bir LİG KAYNAĞI. Akış:
  GET  /connect        (giriş gerekli) → {url}: imzalı + kullanıcıya bağlı + 10 dk'lık state, PKCE (S256); istemci url'ye gider
  GET  /callback       Yahoo buradan döner (tarayıcı yönlendirmesi, Authorization başlığı YOK → kimlik state'ten); kod → token, DB'de ŞİFRELİ
  GET  /status         {configured, connected, leagues:[bağlı fa ligleri]}
  GET  /leagues        kullanıcının güncel sezon Yahoo NBA ligleri (canlı)
  POST /leagues/import {league_key} → fa_* tablolarına ekran görüntüsü akışıyla AYNI biçimde yazar (sohbet/trade/waiver mantığı değişmez)
  POST /sync/{fa_league_id}   "Sync now" (en az 5 dk arayla; günde bir de otomatik yenilenir)
  GET  /leagues/{fa_league_id}/summary   matchup + son hareketler + son senkron
  POST /disconnect     token silinir, bağlı liglerin otomatik yenilemesi durur (kadrolar kalır)
YAHOO_CLIENT_ID / YAHOO_CLIENT_SECRET yoksa özellik KAPALI (status.configured=false, uçlar 503) — site/test etkilenmez. Anahtar, kod, token
ASLA loglanmaz. Yahoo'ya yalnız okuma izni (fspt-r).
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.fantasy_assistant import yahoo as Y  # noqa: E402

from . import fantasy_assistant as fa  # noqa: E402
from .auth import SECRET_KEY, get_current_user, get_optional_user  # noqa: E402
from .db import get_conn  # noqa: E402
from .rankit_live_sync import background_jobs_enabled  # noqa: E402

log = logging.getLogger("fantasy_yahoo")
router = APIRouter(prefix="/api/fantasy/yahoo", tags=["Fantasy Yahoo"])

SEASON = "2026-27"
MANUAL_SYNC_MIN_SECONDS = 300
AUTO_SYNC_HOURS = 24
PCT_BATCH = 25                 # Yahoo player_keys sınırı
FRONT_PATH = "/basketball/fantasy/league-assistant"


class _RedactOAuth(logging.Filter):
    """uvicorn erişim günlüğü callback adresini (?code=…&state=…) tam yazar → tek kullanımlık kod/state'i maskele."""

    _RX = None

    def filter(self, record: logging.LogRecord) -> bool:
        import re
        rx = _RedactOAuth._RX or re.compile(r"([?&](?:code|state|access_token|refresh_token)=)[^&\s\"]+")
        _RedactOAuth._RX = rx
        if isinstance(record.args, tuple):
            record.args = tuple(rx.sub(r"\1[redacted]", a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = rx.sub(r"\1[redacted]", record.msg)
        return True


for _name in ("uvicorn.access", "uvicorn", "gunicorn.access"):
    logging.getLogger(_name).addFilter(_RedactOAuth())


def configured() -> bool:
    return bool(os.environ.get("YAHOO_CLIENT_ID", "").strip() and os.environ.get("YAHOO_CLIENT_SECRET", "").strip())


def redirect_uri() -> str:
    return os.environ.get("YAHOO_REDIRECT_URI", "").strip() or Y.DEFAULT_REDIRECT_URI


def _front(query: str) -> str:
    base = os.environ.get("YAHOO_FRONTEND_URL", "").strip().rstrip("/")
    if not base:
        u = urlparse(redirect_uri())
        base = f"{u.scheme}://{u.netloc}"
    return f"{base}{FRONT_PATH}?{query}"


def _require() -> None:
    if not configured():
        raise HTTPException(503, "Yahoo connection is not available yet")


def _http() -> httpx.Client:
    """Testlerde değiştirilir (sahte taşıma)."""
    return httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0), headers={"User-Agent": "PrimaryArch/1.0 (+https://primaryarch.net)"})


def _now() -> int:
    return int(time.time())


def _uid(user) -> int:
    return fa._uid(user)


# ── Token yaşam döngüsü ─────────────────────────────────────────────────────

def _token_request(data: dict) -> dict:
    cid, sec = os.environ["YAHOO_CLIENT_ID"].strip(), os.environ["YAHOO_CLIENT_SECRET"].strip()
    try:
        with _http() as c:
            r = c.post(Y.TOKEN_URL, data=data, auth=(cid, sec))
    except httpx.HTTPError as e:
        log.warning("yahoo token request failed: %s", type(e).__name__)
        raise Y.YahooError("Couldn't reach Yahoo. Please try again.")
    if r.status_code != 200:
        # Yahoo hata gövdesi kod/anahtar içermez ama yine de yalnız tür + status loglanır
        log.warning("yahoo token endpoint status=%s", r.status_code)
        raise Y.YahooError("Yahoo refused the sign-in. Please reconnect.", r.status_code)
    return Y.parse_token_response(r.json())


def _save_tokens(conn, uid: int, tok: dict, keep_refresh: str | None = None) -> None:
    refresh = tok.get("refresh") or keep_refresh
    if not refresh:
        raise Y.YahooError("Yahoo did not return a refresh token.")
    conn.execute("""INSERT INTO yahoo_connections (user_id, guid, access_enc, refresh_enc, expires_at) VALUES (?,?,?,?,?)
        ON CONFLICT(user_id) DO UPDATE SET access_enc=excluded.access_enc, refresh_enc=excluded.refresh_enc, expires_at=excluded.expires_at,
        guid=COALESCE(excluded.guid, yahoo_connections.guid)""",
                 (uid, tok.get("guid"), Y.encrypt(SECRET_KEY, tok["access"]), Y.encrypt(SECRET_KEY, refresh), tok["expires_at"]))
    conn.commit()


def _connection(conn, uid: int):
    return conn.execute("SELECT * FROM yahoo_connections WHERE user_id=?", (uid,)).fetchone()


def _access_token(conn, uid: int, force_refresh: bool = False) -> str:
    row = _connection(conn, uid)
    if not row:
        raise Y.YahooError("Yahoo is not connected.", 401)
    if not force_refresh and row["expires_at"] - 60 > _now():
        return Y.decrypt(SECRET_KEY, row["access_enc"])
    refresh = Y.decrypt(SECRET_KEY, row["refresh_enc"])
    tok = _token_request({"grant_type": "refresh_token", "refresh_token": refresh, "redirect_uri": redirect_uri()})
    _save_tokens(conn, uid, tok, keep_refresh=refresh)
    return tok["access"]


def _get(conn, uid: int, path: str) -> dict:
    """Yahoo Fantasy GET (JSON). 401 → bir kez token yenile. 999/429 → hız sınırı mesajı."""
    url = Y.API_BASE + path + ("&" if "?" in path else "?") + "format=json"
    for attempt in (0, 1):
        tok = _access_token(conn, uid, force_refresh=attempt == 1)
        t0 = time.perf_counter()
        stem = path.split(";")[0].split("?")[0]
        try:
            with _http() as c:
                r = c.get(url, headers={"Authorization": f"Bearer {tok}"})
        except httpx.HTTPError as e:
            log.warning("yahoo api failed: %s path=%s ms=%d", type(e).__name__, stem, (time.perf_counter() - t0) * 1000)
            raise Y.YahooError("Couldn't reach Yahoo. Please try again.")
        log.info("yahoo api status=%s path=%s ms=%d", r.status_code, stem, (time.perf_counter() - t0) * 1000)
        if r.status_code == 401:
            if attempt == 0:
                continue
            raise Y.YahooError("Yahoo sign-in expired. Please reconnect Yahoo.", 401)
        if r.status_code in (429, 999):
            raise Y.YahooError("Yahoo is limiting requests right now. Try again in a few minutes.", r.status_code)
        if r.status_code != 200:
            # Yahoo'nun hata gövdesi (genel açıklama; token/kod içermez) — canlıda 403/400 nedenini görmek için ilk 300 karakter
            log.warning("yahoo api status=%s path=%s body=%s", r.status_code, stem, " ".join(r.text.split())[:300])
            if r.status_code == 403:
                # Fantasy Sports API erişimi Yahoo'da ayrı başvuru/onay ister (sports.yahoo.com/developer/access); onaysız uygulamada token çalışır ama API 403 verir
                raise Y.YahooError("Yahoo hasn't approved this app for Fantasy data yet. Use screenshots meanwhile.", 403)
            raise Y.YahooError(f"Yahoo returned an error ({r.status_code}).", r.status_code)
        try:
            return r.json()
        except ValueError:
            raise Y.YahooError("Yahoo sent an unreadable response.")
    raise Y.YahooError("Yahoo sign-in expired. Please reconnect.", 401)


def _wrap(fn, raw=None):
    """YahooError → durum eşleme. Beklenmeyen hata (çoğu zaman Yahoo JSON şeklinin belgeden farklı olması): JSON 502 + loga yanıtın YAPISI (değer yok)."""
    try:
        return fn()
    except Y.YahooError as e:
        # 401 ASLA aynen dönmez (istemci 401'de siteden çıkış yapar) → 409. 502/503/504 de DÖNMEZ: Railway ağ geçidi uygulamanın 502'sini kendi sayfasıyla
        # değiştiriyor (JSON mesaj kayboluyor, istemci "Request failed (502)" görüyor) → yukarı akış hataları 424
        raise HTTPException(409 if e.status in (401, 409) else 429 if e.status == 429 else 424, str(e))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        log.error("yahoo response not understood: %s: %s shape=%s", type(e).__name__, e, json.dumps(Y.shape_hint(raw), default=str)[:1500] if raw is not None else "-")
        raise HTTPException(424, "Yahoo sent data we couldn't read yet. We've logged it — please try again later.")


# ── OAuth ───────────────────────────────────────────────────────────────────

@router.get("/status")
def status(user=Depends(get_optional_user)):
    out = {"configured": configured(), "connected": False, "leagues": []}
    if not configured() or not user:
        return out
    with get_conn() as conn:
        out["connected"] = bool(_connection(conn, _uid(user)))
        rows = conn.execute("SELECT id, name, yahoo_league_key, yahoo_synced_at FROM fa_leagues WHERE yahoo_user_id=?", (_uid(user),)).fetchall()
        out["leagues"] = [{"id": r["id"], "name": r["name"], "league_key": r["yahoo_league_key"], "synced_at": r["yahoo_synced_at"]} for r in rows]
    return out


@router.get("/connect")
def connect(lang: str = Query("en", max_length=8), user=Depends(get_current_user)):
    """Yahoo yetkilendirme adresini döner (tarayıcı gezintisi Authorization başlığı taşıyamadığı için istemci {url}'ye kendisi gider)."""
    _require()
    uid = _uid(user)
    verifier, challenge = Y.new_pkce()
    nonce = secrets.token_urlsafe(16)
    with get_conn() as conn:
        conn.execute("DELETE FROM yahoo_oauth_pending WHERE expires_at < ?", (_now(),))
        conn.execute("INSERT INTO yahoo_oauth_pending (nonce, user_id, verifier, expires_at) VALUES (?,?,?,?)", (nonce, uid, verifier, _now() + Y.STATE_TTL))
        conn.commit()
    state = Y.sign_state(SECRET_KEY, nonce, uid)
    return {"url": Y.authorize_url(os.environ["YAHOO_CLIENT_ID"].strip(), redirect_uri(), state, challenge, lang)}


@router.get("/callback")
def callback(code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    """Yahoo dönüşü. Her sonuç, kullanıcıyı asistan sayfasına `?yahoo=connected|error` ile yönlendirir (kod/token URL'de kalmaz)."""
    if not configured():
        return RedirectResponse(_front("yahoo=error&reason=unavailable"), status_code=302)
    if error or not code or not state:
        return RedirectResponse(_front("yahoo=error&reason=denied"), status_code=302)
    try:
        nonce, uid = Y.verify_state(SECRET_KEY, state)
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM yahoo_oauth_pending WHERE nonce=? AND user_id=?", (nonce, uid)).fetchone()
            conn.execute("DELETE FROM yahoo_oauth_pending WHERE nonce=?", (nonce,))        # tek kullanımlık
            conn.commit()
            if not row or row["expires_at"] < _now():
                raise Y.YahooError("Sign-in expired. Please start again.")
            tok = _token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(), "code_verifier": row["verifier"]})
            # Bir Yahoo hesabı aynı anda TEK Primary Arch hesabına bağlı (başkasının bağlantısı sessizce devralınmaz)
            if tok.get("guid") and conn.execute("SELECT 1 FROM yahoo_connections WHERE guid=? AND user_id<>?", (tok["guid"], uid)).fetchone():
                return RedirectResponse(_front("yahoo=error&reason=in_use"), status_code=302)
            _save_tokens(conn, uid, tok)
    except Y.YahooError as e:
        log.info("yahoo callback rejected: %s", e)
        return RedirectResponse(_front("yahoo=error&reason=failed"), status_code=302)
    return RedirectResponse(_front("yahoo=connected"), status_code=302)


@router.post("/disconnect")
def disconnect(user=Depends(get_current_user)):
    _require()
    uid = _uid(user)
    with get_conn() as conn:
        conn.execute("DELETE FROM yahoo_connections WHERE user_id=?", (uid,))
        conn.execute("DELETE FROM yahoo_oauth_pending WHERE user_id=?", (uid,))
        conn.execute("UPDATE fa_leagues SET yahoo_user_id=NULL WHERE yahoo_user_id=?", (uid,))       # kadrolar kalır, otomatik yenileme durur
        conn.commit()
    return {"ok": True}


# ── Ligler ──────────────────────────────────────────────────────────────────

def _adopt_guid(conn, uid: int, raw: dict) -> None:
    """get_token'daki xoauth_yahoo_guid "deprecated": yoksa ilk başarılı users;use_login=1 yanıtındaki guid benimsenir. Başka hesapta bağlıysa
    bu bağlantı geri alınır (bir Yahoo hesabı = tek Primary Arch hesabı)."""
    row = conn.execute("SELECT guid FROM yahoo_connections WHERE user_id=?", (uid,)).fetchone()
    if not row or row["guid"]:
        return
    guid = Y.parse_guid(raw)
    if not guid:
        return
    if conn.execute("SELECT 1 FROM yahoo_connections WHERE guid=? AND user_id<>?", (guid, uid)).fetchone():
        conn.execute("DELETE FROM yahoo_connections WHERE user_id=?", (uid,))
        conn.commit()
        raise Y.YahooError("That Yahoo account is already connected to another Primary Arch account.", 409)
    conn.execute("UPDATE yahoo_connections SET guid=? WHERE user_id=?", (guid, uid))
    conn.commit()


@router.get("/leagues")
def my_leagues(user=Depends(get_current_user)):
    _require()
    uid = _uid(user)
    year = Y.current_nba_season_year(SEASON)
    with get_conn() as conn:
        raw = _wrap(lambda: _get(conn, uid, f"users;use_login=1/games;game_codes=nba;seasons={year}/leagues"))
        _wrap(lambda: _adopt_guid(conn, uid, raw))
        leagues = _wrap(lambda: Y.parse_leagues(raw), raw)
        linked = {r["yahoo_league_key"]: r["id"] for r in conn.execute("SELECT id, yahoo_league_key FROM fa_leagues WHERE yahoo_user_id=?", (uid,))}
    return {"leagues": [{**lg, "linked_league_id": linked.get(lg["league_key"])} for lg in leagues]}


class ImportBody(BaseModel):
    league_key: str = Field(..., min_length=3, max_length=40, pattern=r"^[0-9]+\.l\.[0-9]+$")


@router.post("/leagues/import")
def import_league(body: ImportBody, user=Depends(get_current_user)):
    _require()
    fa._require_configured()
    uid = _uid(user)
    with get_conn() as conn:
        return _wrap(lambda: sync_league(conn, uid, body.league_key, None, force=True))


@router.post("/sync/{league_id}")
def sync_now(league_id: int, force: bool = False, user=Depends(get_current_user)):
    _require()
    uid = _uid(user)
    with get_conn() as conn:
        lg = fa._league(conn, league_id, user)
        row = conn.execute("SELECT yahoo_league_key, yahoo_user_id FROM fa_leagues WHERE id=?", (lg["id"],)).fetchone()
        if not row["yahoo_league_key"]:
            raise HTTPException(409, "This league isn't linked to Yahoo")
        if row["yahoo_user_id"] != uid:
            raise HTTPException(403, "Only the person who connected Yahoo can sync this league")
        return _wrap(lambda: sync_league(conn, uid, row["yahoo_league_key"], lg["id"], force=force))


@router.get("/roster")
def my_roster(size: int = Query(13, ge=1, le=30), league_id: Optional[int] = None, user=Depends(get_current_user)):
    """Diğer fantasy araçları (Simülatör / Takas / Bu hafta) için "Yahoo roster" kaynağı: kullanıcının Yahoo'dan içe aktarılmış takımının
    eşleşen oyuncu id'leri. Format kadro boyutundan (`size`) büyükse değere göre en iyi `size` alınır, bırakılanlar `dropped`ta; küçükse `short`."""
    with get_conn() as conn:
        q = ("SELECT l.id FROM fa_leagues l JOIN fa_league_members m ON m.league_id=l.id AND m.user_id=? "
             "WHERE l.yahoo_league_key IS NOT NULL AND m.my_team_id IS NOT NULL" + (" AND l.id=?" if league_id else "") + " ORDER BY l.id DESC LIMIT 1")
        row = conn.execute(q, (_uid(user), league_id) if league_id else (_uid(user),)).fetchone()
        if not row:
            return {"available": False}
        lg = fa._league(conn, row["id"], user)
        rows = conn.execute("SELECT player_id, raw_name FROM fa_roster WHERE team_id=? ORDER BY id", (lg["my_team_id"],)).fetchall()
        matched = [r for r in rows if r["player_id"] is not None]
        df = fa._pool_df(lg["scoring"]).drop_duplicates("PLAYER_ID").set_index("PLAYER_ID")
        matched = [r for r in matched if r["player_id"] in df.index]
        matched.sort(key=lambda r: -float(df.at[r["player_id"], "VALUE"]))
        keep, drop = matched[:size], matched[size:]
        return {"available": True, "league_id": lg["id"], "league_name": lg["name"], "synced_at": lg.get("yahoo_synced_at"),
                "players": [int(r["player_id"]) for r in keep], "dropped": [r["raw_name"] for r in drop], "size": size,
                "unmatched": len(rows) - len(matched), "short": len(keep) < size}


@router.get("/leagues/{league_id}/summary")
def summary(league_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        lg = fa._league(conn, league_id, user)
        if not lg.get("yahoo_league_key"):
            raise HTTPException(404, "This league isn't linked to Yahoo")
        return {"league_key": lg["yahoo_league_key"], "synced_at": lg.get("yahoo_synced_at"), "settings": json.loads(lg.get("yahoo_settings") or "{}"),
                **{k: v for k, v in league_data(conn, league_id).items()}}


# ── Senkron ─────────────────────────────────────────────────────────────────

def _today() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def _put_data(conn, league_id: int, kind: str, payload) -> None:
    conn.execute("INSERT OR REPLACE INTO yahoo_league_data (league_id, kind, payload, fetched_at) VALUES (?,?,?,datetime('now'))",
                 (league_id, kind, json.dumps(payload, ensure_ascii=False)))


def league_data(conn, league_id: int) -> dict:
    return {r["kind"]: json.loads(r["payload"]) for r in conn.execute("SELECT kind, payload FROM yahoo_league_data WHERE league_id=?", (league_id,))}


def _parse(fn, raw, what: str):
    """Ayrıştırıcı hatası → YahooError (kullanıcıya nazik mesaj) + loga yanıt yapısı; böylece canlıda Yahoo şekli farklıysa nedeni görürüz."""
    try:
        return fn(raw)
    except Y.YahooError:
        raise
    except Exception as e:  # noqa: BLE001
        log.error("yahoo %s not understood: %s: %s shape=%s", what, type(e).__name__, e, json.dumps(Y.shape_hint(raw), default=str)[:1500])
        raise Y.YahooError("Yahoo sent data we couldn't read yet. We've logged it — please try again later.", 502)


def sync_league(conn, uid: int, league_key: str, fa_league_id: int | None, force: bool = False) -> dict:
    """Yahoo ligini fa_* tablolarına yaz (ekran görüntüsü akışıyla aynı biçim: fa_teams + fa_roster{raw_name, player_id}) ve ek veriyi sakla."""
    if fa_league_id is None:
        r = conn.execute("SELECT id FROM fa_leagues WHERE yahoo_user_id=? AND yahoo_league_key=?", (uid, league_key)).fetchone()
        fa_league_id = r["id"] if r else None
    if fa_league_id is not None and not force:
        r = conn.execute("SELECT yahoo_synced_at FROM fa_leagues WHERE id=?", (fa_league_id,)).fetchone()
        if r and r["yahoo_synced_at"]:
            age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(r["yahoo_synced_at"]).replace(tzinfo=dt.timezone.utc)).total_seconds()
            if age < MANUAL_SYNC_MIN_SECONDS:
                return {"league_id": fa_league_id, "skipped": True, "reason": "Synced a moment ago", "synced_at": r["yahoo_synced_at"]}
    settings = _parse(Y.parse_settings, _get(conn, uid, f"league/{league_key}/settings"), "settings")
    scoring, warning = Y.our_scoring(settings)
    teams = _parse(Y.parse_teams_with_rosters, _get(conn, uid, f"league/{league_key}/teams/roster"), "roster")
    if not teams:
        raise Y.YahooError("Yahoo returned no teams for this league.")
    df = fa._pool_df(scoring)
    index = fa._index(df)
    if fa_league_id is None:
        n = conn.execute("SELECT COUNT(*) FROM fa_league_members WHERE user_id=? AND role='owner'", (uid,)).fetchone()[0]
        if n >= fa.MAX_OWNED_LEAGUES:
            raise Y.YahooError(f"You can own up to {fa.MAX_OWNED_LEAGUES} leagues. Remove one first.")
        name = next((x["name"] for x in _league_names(conn, uid) if x["league_key"] == league_key), None) or f"Yahoo league {league_key.split('.l.')[-1]}"
        cur = conn.execute("INSERT INTO fa_leagues (user_id,name,platform,scoring,invite_code,yahoo_league_key,yahoo_user_id) VALUES (?,?,?,?,?,?,?)",
                           (uid, name[:60], "yahoo", scoring, fa._new_code(), league_key, uid))
        fa_league_id = cur.lastrowid
        conn.execute("INSERT INTO fa_league_members (league_id,user_id,role) VALUES (?,?, 'owner')", (fa_league_id, uid))
    conn.execute("UPDATE fa_leagues SET scoring=?, yahoo_settings=?, yahoo_user_id=? WHERE id=?", (scoring, json.dumps(settings, ensure_ascii=False), uid, fa_league_id))
    key_to_pid, unmatched, mine_team, n_players = {}, [], None, 0
    for t in teams:
        row = conn.execute("SELECT id FROM fa_teams WHERE league_id=? AND yahoo_team_key=?", (fa_league_id, t["team_key"])).fetchone()
        if row:
            tid = row["id"]
            conn.execute("UPDATE fa_teams SET name=?, updated_by=?, updated_at=datetime('now') WHERE id=?", (t["name"][:60] or "Team", uid, tid))
            conn.execute("DELETE FROM fa_roster WHERE team_id=?", (tid,))
        else:
            tid = conn.execute("INSERT INTO fa_teams (league_id,name,yahoo_team_key,updated_by,updated_at) VALUES (?,?,?,?,datetime('now'))",
                               (fa_league_id, t["name"][:60] or "Team", t["team_key"], uid)).lastrowid
        seen = set()
        for p in t["players"][:fa.MAX_PLAYERS_PER_TEAM]:
            pid, _, _ = index.match(p["name"])
            if pid is not None and pid in seen:
                continue
            if pid is not None:
                seen.add(pid)
                key_to_pid[p["player_key"]] = pid
            else:
                unmatched.append({"team": t["name"], "name": p["name"]})
            conn.execute("INSERT INTO fa_roster (team_id,raw_name,player_id) VALUES (?,?,?)", (tid, p["name"], pid))
            n_players += 1
        if t["is_mine"]:
            mine_team = (tid, t["team_key"])
    if mine_team:
        other = conn.execute("SELECT 1 FROM fa_league_members WHERE league_id=? AND my_team_id=? AND user_id<>?", (fa_league_id, mine_team[0], uid)).fetchone()
        if not other:
            conn.execute("UPDATE fa_league_members SET my_team_id=? WHERE league_id=? AND user_id=?", (mine_team[0], fa_league_id, uid))
    # Ek veri: ownership, matchup, hareketler — her biri bağımsız; biri başarısız olsa kadro senkronu bozulmaz
    extras = {"percent_owned": 0, "matchup": False, "transactions": 0, "warnings": [warning] if warning else []}
    try:
        extras["percent_owned"] = _save_pct_owned(conn, uid, key_to_pid)
    except Y.YahooError as e:
        extras["warnings"].append(f"Ownership data skipped: {e}")
    wk = settings.get("current_week")
    try:
        m = Y.parse_matchup(_get(conn, uid, f"league/{league_key}/scoreboard" + (f";week={wk}" if wk else "")), mine_team[1] if mine_team else None)
        if m:
            _put_data(conn, fa_league_id, "matchup", m)
            extras["matchup"] = True
    except Y.YahooError as e:
        extras["warnings"].append(f"Matchup skipped: {e}")
    try:
        tr = Y.parse_transactions(_get(conn, uid, f"league/{league_key}/transactions"))
        _put_data(conn, fa_league_id, "transactions", tr)
        extras["transactions"] = len(tr)
    except Y.YahooError as e:
        extras["warnings"].append(f"Transactions skipped: {e}")
    conn.execute("UPDATE fa_leagues SET yahoo_synced_at=datetime('now') WHERE id=?", (fa_league_id,))
    conn.commit()
    lg = conn.execute("SELECT id,name,platform,scoring,yahoo_synced_at FROM fa_leagues WHERE id=?", (fa_league_id,)).fetchone()
    return {"league_id": fa_league_id, "name": lg["name"], "scoring": lg["scoring"], "synced_at": lg["yahoo_synced_at"], "teams": len(teams),
            "players": n_players, "matched": n_players - len(unmatched), "unmatched": unmatched, **extras}


def _league_names(conn, uid: int) -> list[dict]:
    try:
        raw = _get(conn, uid, f"users;use_login=1/games;game_codes=nba;seasons={Y.current_nba_season_year(SEASON)}/leagues")
        _adopt_guid(conn, uid, raw)
        return Y.parse_leagues(raw)
    except Y.YahooError as e:
        if e.status == 409:
            raise
        return []


def _save_pct_owned(conn, uid: int, key_to_pid: dict[str, int]) -> int:
    keys = list(key_to_pid)
    saved, today = 0, _today()
    for i in range(0, len(keys), PCT_BATCH):
        batch = keys[i:i + PCT_BATCH]
        got = Y.parse_percent_owned(_get(conn, uid, f"players;player_keys={','.join(batch)}/percent_owned"))
        for k, pct in got.items():
            if k in key_to_pid:
                conn.execute("INSERT OR REPLACE INTO yahoo_pct_owned (player_id, day, pct) VALUES (?,?,?)", (key_to_pid[k], today, pct))
                saved += 1
    return saved


def owned_map(conn, player_ids: list[int]) -> dict[int, dict]:
    """player_id → {pct, change_7d} (son kayıt ve ≥1 gün önceki en eski ≤7 günlük kayıt farkı)."""
    if not player_ids:
        return {}
    out = {}
    qs = ",".join("?" * len(player_ids))
    week_ago = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).strftime("%Y-%m-%d")
    for pid, pct, day in conn.execute(f"SELECT player_id, pct, day FROM yahoo_pct_owned WHERE player_id IN ({qs}) AND day >= ? ORDER BY day", [*player_ids, week_ago]):
        rec = out.setdefault(pid, {"first": pct, "first_day": day})
        rec["pct"], rec["day"] = pct, day
    return {pid: {"pct": r["pct"], "change_7d": round(r["pct"] - r["first"], 1) if r["day"] != r["first_day"] else None} for pid, r in out.items()}


def global_owned_change(conn, days: int = 7) -> dict[int, float]:
    """Yahoo ownership: tüm oyuncular için son ~7 günlük yüzde değişimi (Content Studio waiver yükselenleri). Veri yoksa {}."""
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    first, last = {}, {}
    for pid, pct, day in conn.execute("SELECT player_id, pct, day FROM yahoo_pct_owned WHERE day >= ? ORDER BY day", (since,)):
        first.setdefault(pid, (day, pct))
        last[pid] = (day, pct)
    return {pid: round(last[pid][1] - first[pid][1], 1) for pid in first if last[pid][0] != first[pid][0]}


# ── Günde bir otomatik yenileme ─────────────────────────────────────────────

def auto_tick() -> int:
    """Son yenilemesi AUTO_SYNC_HOURS'tan eski bağlı ligleri sırayla yenile (azami 5/tur, aralarında bekle). Yenilenen sayısı."""
    if not configured():
        return 0
    n = 0
    with get_conn() as conn:
        rows = conn.execute(f"""SELECT id, yahoo_league_key, yahoo_user_id FROM fa_leagues WHERE yahoo_user_id IS NOT NULL AND yahoo_league_key IS NOT NULL
            AND (yahoo_synced_at IS NULL OR yahoo_synced_at < datetime('now','-{AUTO_SYNC_HOURS} hours')) LIMIT 5""").fetchall()
    for r in rows:
        with get_conn() as conn:
            try:
                sync_league(conn, r["yahoo_user_id"], r["yahoo_league_key"], r["id"], force=True)
                n += 1
            except Y.YahooError as e:
                log.warning("yahoo auto sync failed league=%s status=%s", r["id"], e.status)
            except Exception as e:  # noqa: BLE001
                log.warning("yahoo auto sync error league=%s: %s", r["id"], type(e).__name__)
        time.sleep(2)
    return n


def _worker() -> None:
    time.sleep(120)
    while True:
        try:
            auto_tick()
        except Exception as exc:  # noqa: BLE001 — iş parçacığı asla ölmesin
            print(f"[fantasy-yahoo] failed: {type(exc).__name__}", flush=True)
        time.sleep(1800)


def start_yahoo_sync() -> None:
    if configured() and background_jobs_enabled() and os.environ.get("YAHOO_AUTO_SYNC", "1") != "0":
        threading.Thread(target=_worker, name="fantasy-yahoo-sync", daemon=True).start()
