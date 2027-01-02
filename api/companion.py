"""Eşlik (companion) uygulamalar için ortak hesap: giriş devri yardımcıları + belge eşitleme (/api/companion/{app}/docs).

Uygulama listesi env COMPANION_APPS'ten ("kimlik=scheme,kimlik2=scheme2"); boşsa yalnız rankit. Scheme ASLA istemciden alınmaz.
Belge gövdesinin anlamı bilinmez (JSON); yalnız oturumdaki kullanıcının kendi belgeleri. Çakışma iyimser kilit (base_rev) ile: sessiz ezme YOK.
Sınırlar: belge 512 KB, hesap+uygulama başına 500 belge ve 25 MB, kullanıcı başına hız sınırı. Silme = mezar taşı (90 gün).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from .auth import TOKEN_EXPIRE_DAYS, create_token, get_current_user
from .db import get_conn
from .errors import api_error

router = APIRouter(prefix="/api/companion", tags=["companion"])

DEFAULT_APP = "rankit"
DOC_MAX_BYTES = 512 * 1024
MAX_DOCS = 500
MAX_TOTAL_BYTES = 25 * 1024 * 1024
TOMBSTONE_DAYS = 90
WRITE_LIMIT, READ_LIMIT, WINDOW = 60, 240, 60          # kullanıcı başına dakikada
LIST_MAX = 500
_APP_RX = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
_SCHEME_RX = re.compile(r"^[a-z][a-z0-9+.\-]{1,31}$")
_DOC_RX = re.compile(r"^[A-Za-z0-9._:\-]{1,128}$")
_hits: dict = {}
_hits_lock = threading.Lock()


def apps() -> dict[str, str]:
    """{uygulama kimliği: deep-link scheme}. Her istekte env'den okunur (yeniden başlatma gerekmez); bozuk girdi atlanır; rankit her zaman var."""
    out = {DEFAULT_APP: "rankit"}
    for part in os.environ.get("COMPANION_APPS", "").split(","):
        if "=" not in part:
            continue
        a, sch = (x.strip().lower() for x in part.split("=", 1))
        if _APP_RX.match(a) and _SCHEME_RX.match(sch) and a != DEFAULT_APP:
            out[a] = sch
    return out


def resolve_app(app: Optional[str]) -> tuple[str, str]:
    """(kimlik, scheme); bilinmeyen uygulama → 400."""
    a = (app or DEFAULT_APP).strip().lower() or DEFAULT_APP
    m = apps()
    if a not in m:
        raise api_error(400, "auth.unknown_app", "Unknown app")
    return a, m[a]


def _rate(uid: int, kind: str, limit: int) -> None:
    now = time.time()
    key = (uid, kind)
    with _hits_lock:
        h = [t for t in _hits.get(key, []) if now - t < WINDOW]
        h.append(now)
        _hits[key] = h
        if len(_hits) > 20000:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] >= WINDOW]:
                _hits.pop(k, None)
        over = len(h) > limit
    if over:
        raise api_error(429, "companion.rate_limited", "Too many requests — slow down", headers={"Retry-After": str(WINDOW)})


def _ctx(app: str, user, kind: str):
    a = (app or "").strip().lower()
    if a not in apps():
        raise api_error(404, "auth.unknown_app", "Unknown app")
    uid = int(user["sub"])
    _rate(uid, kind, WRITE_LIMIT if kind == "w" else READ_LIMIT)
    return a, uid


def _doc_id(doc_id: str) -> str:
    if not _DOC_RX.match(doc_id or ""):
        raise api_error(400, "companion.invalid_doc_id", "Invalid document id")
    return doc_id


def _purge(conn, uid: int, app: str) -> None:
    """90 günden eski mezar taşlarını siler; silinenin en yüksek seq'i purged_through'a yazılır (istemci 'tam yeniden al' kararı için). Sayaç GERİ GİTMEZ."""
    cut = f"-{TOMBSTONE_DAYS} days"
    top = conn.execute("SELECT MAX(seq) FROM companion_docs WHERE user_id=? AND app=? AND deleted=1 AND deleted_at < datetime('now', ?)", (uid, app, cut)).fetchone()[0]
    if top is None:
        return
    conn.execute("""INSERT INTO companion_counters(user_id, app, counter, purged_through) VALUES(?,?,?,?)
                    ON CONFLICT(user_id, app) DO UPDATE SET purged_through = MAX(purged_through, excluded.purged_through), counter = MAX(counter, excluded.counter)""", (uid, app, top, top))
    conn.execute("DELETE FROM companion_docs WHERE user_id=? AND app=? AND deleted=1 AND deleted_at < datetime('now', ?)", (uid, app, cut))


def _next(conn, uid: int, app: str) -> int:
    """Hesap+uygulama sayacını artırır ve yeni değeri verir (rev ve seq). İlk DML yazma kilidini alır: eşzamanlı yazıcılar sıraya girer."""
    conn.execute("INSERT INTO companion_counters(user_id, app, counter) VALUES(?,?,1) ON CONFLICT(user_id, app) DO UPDATE SET counter = counter + 1", (uid, app))
    return conn.execute("SELECT counter FROM companion_counters WHERE user_id=? AND app=?", (uid, app)).fetchone()[0]


def _meta(r) -> dict:
    return {"id": r["doc_id"], "rev": r["rev"], "updated_at": r["updated_at"], "size": r["size"], "deleted": bool(r["deleted"]), "seq": r["seq"]}


@router.get("/{app}/docs")
def list_docs(app: str, since: int = Query(0, ge=0, description="seq imleci: yalnız bundan sonra değişenler (silinenler dahil)"), limit: int = Query(200, ge=1, le=LIST_MAX),
              floor: Optional[int] = Query(None, ge=0, description="önceki yanıttaki 'floor'; tam listeyi yeniden alırken sayfalar arasında taşınır"), user=Depends(get_current_user)):
    a, uid = _ctx(app, user, "r")
    with get_conn() as conn:
        _purge(conn, uid, a)
        pt = conn.execute("SELECT purged_through FROM companion_counters WHERE user_id=? AND app=?", (uid, a)).fetchone()
        pt = pt[0] if pt else 0
        if since > 0 and since < pt and (floor is None or floor < pt):                   # silme izi temizlendi: istemci silinenleri kaçırmış olabilir
            raise api_error(410, "companion.resync_required", "Your copy is too old — fetch the full list again", floor=pt)
        rows = conn.execute("SELECT doc_id,rev,updated_at,size,deleted,seq FROM companion_docs WHERE user_id=? AND app=? AND seq>? ORDER BY seq LIMIT ?", (uid, a, since, limit + 1)).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    return {"docs": [_meta(r) for r in rows], "cursor": rows[-1]["seq"] if rows else since, "has_more": more, "floor": pt}


@router.get("/{app}/docs/{doc_id}")
def read_doc(app: str, doc_id: str, user=Depends(get_current_user)):
    a, uid = _ctx(app, user, "r")
    _doc_id(doc_id)
    with get_conn() as conn:
        r = conn.execute("SELECT * FROM companion_docs WHERE user_id=? AND app=? AND doc_id=? AND deleted=0", (uid, a, doc_id)).fetchone()
    if not r:
        raise api_error(404, "companion.doc_not_found", "Document not found")
    return {**_meta(r), "body": json.loads(r["body"])}


@router.put("/{app}/docs/{doc_id}")
async def put_doc(app: str, doc_id: str, request: Request, user=Depends(get_current_user)):
    """Gövde: {"base_rev": <int>, "body": <herhangi JSON>}. base_rev=0 → yeni belge; sunucudaki rev ile eşleşmezse 409 (params.rev = sunucudaki rev)."""
    a, uid = _ctx(app, user, "w")
    _doc_id(doc_id)
    raw = await request.body()
    if len(raw) > DOC_MAX_BYTES + 1024:
        raise api_error(413, "companion.doc_too_large", "Document is too large", limit=DOC_MAX_BYTES)
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict) or "body" not in payload:
            raise ValueError
        base_rev = payload.get("base_rev", 0)
        if isinstance(base_rev, bool) or not isinstance(base_rev, int) or base_rev < 0:
            raise ValueError
        text = json.dumps(payload["body"], ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (ValueError, TypeError):
        raise api_error(400, "companion.invalid_body", "Body must be JSON: {\"base_rev\": <int>, \"body\": <any JSON>}")
    size = len(text.encode("utf-8"))
    if size > DOC_MAX_BYTES:
        raise api_error(413, "companion.doc_too_large", "Document is too large", limit=DOC_MAX_BYTES)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")                      # oku-karşılaştır-yaz tek yazma kilidinde: eşzamanlı istek ezemez
        _purge(conn, uid, a)
        seq = _next(conn, uid, a)                                    # yazma kilidi burada alınır; doğrulama başarısızsa istisna geri alır (sayaç harcanmaz)
        cur = conn.execute("SELECT rev,size,deleted FROM companion_docs WHERE user_id=? AND app=? AND doc_id=?", (uid, a, doc_id)).fetchone()
        server_rev = cur["rev"] if cur else 0
        if base_rev != server_rev:
            raise api_error(409, "companion.rev_conflict", "The document changed on the server", rev=server_rev)
        n_live, total = conn.execute("SELECT COUNT(*), COALESCE(SUM(size),0) FROM companion_docs WHERE user_id=? AND app=? AND deleted=0", (uid, a)).fetchone()
        own = cur["size"] if cur and not cur["deleted"] else 0
        if not (cur and not cur["deleted"]) and n_live >= MAX_DOCS:
            raise api_error(413, "companion.doc_limit", "Document limit reached", limit=MAX_DOCS)
        if total - own + size > MAX_TOTAL_BYTES:
            raise api_error(413, "companion.storage_limit", "Storage limit reached", limit=MAX_TOTAL_BYTES)
        if cur:
            conn.execute("""UPDATE companion_docs SET rev=?, body=?, size=?, deleted=0, deleted_at=NULL, seq=?, updated_at=datetime('now')
                            WHERE user_id=? AND app=? AND doc_id=? AND rev=?""", (seq, text, size, seq, uid, a, doc_id, server_rev))
        else:
            conn.execute("INSERT INTO companion_docs(user_id,app,doc_id,rev,body,size,deleted,seq,updated_at) VALUES(?,?,?,?,?,?,0,?,datetime('now'))", (uid, a, doc_id, seq, text, size, seq))
        r = conn.execute("SELECT doc_id,rev,updated_at,size,deleted,seq FROM companion_docs WHERE user_id=? AND app=? AND doc_id=?", (uid, a, doc_id)).fetchone()
    return _meta(r)


@router.delete("/{app}/docs/{doc_id}")
def delete_doc(app: str, doc_id: str, base_rev: Optional[int] = Query(None, ge=0), user=Depends(get_current_user)):
    """Mezar taşı (90 gün; sonra silinir). base_rev verilirse sunucudaki rev ile eşleşmeli (409)."""
    a, uid = _ctx(app, user, "w")
    _doc_id(doc_id)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        seq = _next(conn, uid, a)
        r = conn.execute("SELECT rev,deleted FROM companion_docs WHERE user_id=? AND app=? AND doc_id=?", (uid, a, doc_id)).fetchone()
        if not r or r["deleted"]:
            raise api_error(404, "companion.doc_not_found", "Document not found")
        if base_rev is not None and base_rev != r["rev"]:
            raise api_error(409, "companion.rev_conflict", "The document changed on the server", rev=r["rev"])
        conn.execute("UPDATE companion_docs SET rev=?, body=NULL, size=0, deleted=1, deleted_at=datetime('now'), seq=?, updated_at=datetime('now') WHERE user_id=? AND app=? AND doc_id=?",
                     (seq, seq, uid, a, doc_id))
        out = conn.execute("SELECT doc_id,rev,updated_at,size,deleted,seq FROM companion_docs WHERE user_id=? AND app=? AND doc_id=?", (uid, a, doc_id)).fetchone()
    return _meta(out)


def export_docs(conn, uid: int) -> list[dict]:
    """Veri dışa aktarımı için: kullanıcının silinmemiş belgeleri (uygulama başına, gövdeyle)."""
    out = []
    for r in conn.execute("SELECT app,doc_id,rev,updated_at,body FROM companion_docs WHERE user_id=? AND deleted=0 ORDER BY app,doc_id LIMIT 5000", (uid,)).fetchall():
        try:
            body = json.loads(r["body"])
        except Exception:                                    # noqa: BLE001
            body = None
        out.append({"app": r["app"], "id": r["doc_id"], "rev": r["rev"], "updated_at": r["updated_at"], "body": body})
    return out


# ── Kişi ve giriş kartı: eşlik sunucusu (takım sunucusu) oturum anahtarını HİÇ görmez ────────────────────────────────────────────────────
PASS_SECONDS = 120
PEOPLE_MAX = 200


def _own(app: str) -> str:
    a = (app or "").strip().lower()
    if a not in apps() or a == DEFAULT_APP:
        raise api_error(404, "auth.unknown_app", "Unknown app")
    return a


def is_adult(conn, uid: int, app: str) -> bool:
    r = conn.execute("SELECT adult_at FROM companion_people WHERE user_id=? AND app=?", (uid, app)).fetchone()
    return bool(r and r["adult_at"])


def _person(conn, uid: int, app: str) -> str:
    conn.execute("INSERT INTO companion_people(user_id,app,pid) VALUES(?,?,?) ON CONFLICT(user_id, app) DO NOTHING", (uid, app, secrets.token_hex(16)))
    return conn.execute("SELECT pid FROM companion_people WHERE user_id=? AND app=?", (uid, app)).fetchone()["pid"]


def confirm_adult(conn, uid: int, app: str) -> None:
    """18 yaş onayını bir kez yazar (ilk onayın zamanı korunur)."""
    _person(conn, uid, app)
    conn.execute("UPDATE companion_people SET adult_at=datetime('now') WHERE user_id=? AND app=? AND adult_at IS NULL", (uid, app))


class PassBody(BaseModel):
    # "pass" Python'da ayrılmış sözcük; JSON alanı "ticket"
    ticket: str


class PeopleBody(BaseModel):
    ids: list[str]


@router.get("/{app}/me")
def who_am_i(app: str, user=Depends(get_current_user)):
    """Oturumdaki kişinin takma adı ve 18 yaş onayı. E-posta ve hesap numarası verilmez."""
    _own(app)
    a, uid = _ctx(app, user, "r")
    with get_conn() as conn:
        name = conn.execute("SELECT username FROM users WHERE id=?", (uid,)).fetchone()["username"]
        return {"name": name, "adult": is_adult(conn, uid, a)}


@router.post("/{app}/ticket")
def make_ticket(app: str, user=Depends(get_current_user)):
    """Tek kullanımlık giriş kartı. 18 yaş onayı yoksa 403."""
    _own(app)
    a, uid = _ctx(app, user, "w")
    raw = secrets.token_urlsafe(32)
    exp = (datetime.utcnow() + timedelta(seconds=PASS_SECONDS)).strftime(_TS)
    with get_conn() as conn:
        if not is_adult(conn, uid, a):
            raise api_error(403, "companion.adult_required", "Confirm that you are 18 or older — sign in again")
        conn.execute("DELETE FROM companion_passes WHERE expires_at < datetime('now')")
        conn.execute("INSERT INTO companion_passes(pass_hash,user_id,app,expires_at) VALUES(?,?,?,?)", (_h(raw), uid, a, exp))
    return {"ticket": raw, "expires_in": PASS_SECONDS}


@router.post("/{app}/ticket/check")
def check_ticket(app: str, body: PassBody):
    """Eşlik sunucusu çağırır: kartı harcar, rastgele kişi kimliğini ve takma adı verir. Kartın kendisi yetkidir, ayrı anahtar gerekmez."""
    a = _own(app)
    bad = api_error(401, "companion.ticket_invalid", "This sign-in ticket is no longer valid")
    if not body.ticket or len(body.ticket) > 200:
        raise bad
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")                                    # iki istek aynı kartı harcayamaz
        r = conn.execute("""SELECT p.user_id, u.username, u.is_banned FROM companion_passes p JOIN users u ON u.id=p.user_id
                            WHERE p.pass_hash=? AND p.app=? AND p.expires_at >= datetime('now')""", (_h(body.ticket), a)).fetchone()
        if not r or r["is_banned"] or not is_adult(conn, r["user_id"], a):
            raise bad
        conn.execute("DELETE FROM companion_passes WHERE pass_hash=?", (_h(body.ticket),))
        return {"id": _person(conn, r["user_id"], a), "name": r["username"]}


@router.post("/{app}/people/gone")
def people_gone(app: str, body: PeopleBody):
    """Verilen kimliklerden artık hesabı olmayanlar: eşlik sunucusu onların verisini siler. Kimlikler 128 bit rastgele, tahmin edilemez."""
    a = _own(app)
    ids = list(dict.fromkeys(body.ids))
    if len(ids) > PEOPLE_MAX or any(not re.fullmatch(r"[0-9a-f]{32}", i) for i in ids):
        raise api_error(400, "companion.invalid_people", "Invalid list of people")
    if not ids:
        return {"gone": []}
    with get_conn() as conn:
        have = {r["pid"] for r in conn.execute(f"SELECT pid FROM companion_people WHERE app=? AND pid IN ({','.join('?' * len(ids))})", (a, *ids)).fetchall()}
    return {"gone": [i for i in ids if i not in have]}


# ── Oturum yenileme (YALNIZ eşlik uygulamaları; web ve mevcut uygulama oturumu DEĞİŞMEZ) ─────────────────────────────────────────────
REFRESH_DAYS = 60                # her yenilemede kayar
FAMILY_MAX_DAYS = 180            # ilk girişten itibaren mutlak üst sınır
REPLAY_WINDOW_SECONDS = 60       # harcanmış anahtarın (yanıtı ağda kaybolduysa) yeniden denenebileceği pencere
_TS = "%Y-%m-%d %H:%M:%S"


class RefreshBody(BaseModel):
    refresh_token: str


def _h(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_refresh(conn, uid: int, app: str, tv: int, family: Optional[str] = None, family_expires_at: Optional[str] = None) -> tuple[str, int]:
    """Yeni yenileme anahtarı (ham değer yalnız bir kez döner; DB'de yalnız özeti). Döner (ham, geçerlilik_saniyesi)."""
    raw = secrets.token_urlsafe(48)
    now = datetime.utcnow()
    fam_exp = family_expires_at or (now + timedelta(days=FAMILY_MAX_DAYS)).strftime(_TS)
    exp = min(now + timedelta(days=REFRESH_DAYS), datetime.strptime(fam_exp, _TS))
    conn.execute("INSERT INTO companion_refresh_tokens(user_id,app,family,token_hash,tv,expires_at,family_expires_at) VALUES(?,?,?,?,?,?,?)",
                 (uid, app, family or secrets.token_hex(16), _h(raw), tv, exp.strftime(_TS), fam_exp))
    return raw, max(int((exp - now).total_seconds()), 0)


def _revoke_family(conn, family: str) -> None:
    conn.execute("UPDATE companion_refresh_tokens SET revoked=1 WHERE family=?", (family,))


def _session(uid: int, role: str, refresh: str, ttl: int, user: dict) -> dict:
    return {"token": create_token(uid, role), "expires_in": TOKEN_EXPIRE_DAYS * 86400, "refresh_token": refresh, "refresh_expires_in": ttl, "user": user}


@router.post("/{app}/auth/refresh")
def refresh_session(app: str, body: RefreshBody):
    """Yenileme anahtarı → yeni oturum anahtarı + YENİ yenileme anahtarı (eskisi harcanır). Eski anahtar ikinci kez gelirse aile iptal (tüm zincir), 401 — İSTİSNA: kullanımından <=60 sn sonra ve ondan sonraki anahtar hiç kullanılmamışken (yanıt kaybolduysa) o anahtar iptal edilip yenisi verilir.
    Şifre değişimi/hesap silme/çıkış sonrası da 401. Paralel iki yenileme isteği göndermeyin: ikincisi 'yeniden kullanım' sayılır."""
    a = (app or "").strip().lower()
    if a not in apps() or a == DEFAULT_APP:
        raise api_error(404, "auth.unknown_app", "Unknown app")
    raw = (body.refresh_token or "").strip()
    bad = api_error(401, "auth.refresh_invalid", "Refresh token is invalid or expired — sign in again")
    if not raw or len(raw) > 200:
        raise bad
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")                                    # oku-karar-yaz tek yazma kilidinde: eşzamanlı iki istek sıraya girer
        conn.execute("DELETE FROM companion_refresh_tokens WHERE family_expires_at < datetime('now', '-1 day')")
        row = conn.execute("""SELECT t.id,t.user_id,t.family,t.tv,t.expires_at,t.family_expires_at,t.used_at,t.revoked,t.next_id,t.app,u.role,u.email,u.username,u.is_banned,u.token_version,
                                     CAST((julianday('now') - julianday(t.used_at)) * 86400 AS REAL) AS used_ago
                              FROM companion_refresh_tokens t JOIN users u ON u.id=t.user_id WHERE t.token_hash=?""", (_h(raw),)).fetchone()
        if not row or row["app"] != a:
            raise bad
        tv = int(row["token_version"] or 0)
        if row["revoked"] or int(row["tv"]) != tv or row["expires_at"] < datetime.utcnow().strftime(_TS):
            _revoke_family(conn, row["family"])
            conn.commit()
            raise bad
        if row["is_banned"]:
            _revoke_family(conn, row["family"])
            conn.commit()
            raise api_error(403, "auth.suspended", "This account has been suspended")
        if row["used_at"] is not None:
            # Harcanmış anahtar. Kısa tekrar penceresi: yanıt ağda kaybolduysa istemci eski anahtarla yeniden dener. Yalnız (a) kullanımından <= REPLAY_WINDOW_SECONDS sonra
            # VE (b) zincirde ondan SONRAKİ anahtar hâlâ hiç kullanılmamışken kabul edilir: o anahtar iptal edilir, yerine yenisi verilir. Aksi halde aile iptal (çalıntı sayılır).
            nxt = conn.execute("SELECT id,used_at,revoked FROM companion_refresh_tokens WHERE id=?", (row["next_id"],)).fetchone() if row["next_id"] else None
            if not (nxt and nxt["used_at"] is None and not nxt["revoked"] and row["used_ago"] is not None and row["used_ago"] <= REPLAY_WINDOW_SECONDS):
                _revoke_family(conn, row["family"])
                conn.commit()
                raise bad
            conn.execute("UPDATE companion_refresh_tokens SET revoked=1 WHERE id=?", (nxt["id"],))
        else:
            claimed = conn.execute("UPDATE companion_refresh_tokens SET used_at=datetime('now') WHERE id=? AND used_at IS NULL AND revoked=0", (row["id"],)).rowcount
            if claimed != 1:                                               # BEGIN IMMEDIATE altında olmaması gerekir; yine de güvenli taraf
                _revoke_family(conn, row["family"])
                conn.commit()
                raise bad
        new, ttl = issue_refresh(conn, row["user_id"], a, tv, row["family"], row["family_expires_at"])      # aile süre sınırı UZAMAZ
        conn.execute("UPDATE companion_refresh_tokens SET next_id=(SELECT id FROM companion_refresh_tokens WHERE token_hash=?) WHERE id=?", (_h(new), row["id"]))
    return _session(row["user_id"], row["role"], new, ttl, {"id": row["user_id"], "email": row["email"], "username": row["username"], "role": row["role"]})


@router.post("/{app}/auth/logout")
def logout_session(app: str, body: RefreshBody):
    """Çıkış: anahtarın ailesini iptal eder (tüm zincir). Bilinmeyen/zaten iptal anahtar da 200 (sızıntı yok)."""
    a = (app or "").strip().lower()
    if a not in apps() or a == DEFAULT_APP:
        raise api_error(404, "auth.unknown_app", "Unknown app")
    with get_conn() as conn:
        row = conn.execute("SELECT family FROM companion_refresh_tokens WHERE token_hash=? AND app=?", ((_h((body.refresh_token or "")[:200])), a)).fetchone()
        if row:
            _revoke_family(conn, row["family"])
    return {"ok": True}
