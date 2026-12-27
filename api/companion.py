"""Eşlik (companion) uygulamalar için ortak hesap: giriş devri yardımcıları + belge eşitleme (/api/companion/{app}/docs).

Uygulama listesi env COMPANION_APPS'ten ("kimlik=scheme,kimlik2=scheme2"); boşsa yalnız rankit. Scheme ASLA istemciden alınmaz.
Belge gövdesinin anlamı bilinmez (JSON); yalnız oturumdaki kullanıcının kendi belgeleri. Çakışma iyimser kilit (base_rev) ile: sessiz ezme YOK.
Sınırlar: belge 512 KB, hesap+uygulama başına 500 belge ve 25 MB, kullanıcı başına hız sınırı. Silme = mezar taşı (90 gün).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request

from .auth import get_current_user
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
    conn.execute("DELETE FROM companion_docs WHERE user_id=? AND app=? AND deleted=1 AND deleted_at < datetime('now', ?)", (uid, app, f"-{TOMBSTONE_DAYS} days"))


def _meta(r) -> dict:
    return {"id": r["doc_id"], "rev": r["rev"], "updated_at": r["updated_at"], "size": r["size"], "deleted": bool(r["deleted"]), "seq": r["seq"]}


@router.get("/{app}/docs")
def list_docs(app: str, since: int = Query(0, ge=0, description="seq imleci: yalnız bundan sonra değişenler (silinenler dahil)"), limit: int = Query(200, ge=1, le=LIST_MAX),
              user=Depends(get_current_user)):
    a, uid = _ctx(app, user, "r")
    with get_conn() as conn:
        _purge(conn, uid, a)
        rows = conn.execute("SELECT doc_id,rev,updated_at,size,deleted,seq FROM companion_docs WHERE user_id=? AND app=? AND seq>? ORDER BY seq LIMIT ?", (uid, a, since, limit + 1)).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    return {"docs": [_meta(r) for r in rows], "cursor": rows[-1]["seq"] if rows else since, "has_more": more}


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
        seq = conn.execute("SELECT COALESCE(MAX(seq),0)+1 FROM companion_docs WHERE user_id=? AND app=?", (uid, a)).fetchone()[0]
        if cur:
            conn.execute("""UPDATE companion_docs SET rev=rev+1, body=?, size=?, deleted=0, deleted_at=NULL, seq=?, updated_at=datetime('now')
                            WHERE user_id=? AND app=? AND doc_id=? AND rev=?""", (text, size, seq, uid, a, doc_id, server_rev))
        else:
            conn.execute("INSERT INTO companion_docs(user_id,app,doc_id,rev,body,size,deleted,seq,updated_at) VALUES(?,?,?,?,?,?,0,?,datetime('now'))", (uid, a, doc_id, 1, text, size, seq))
        r = conn.execute("SELECT doc_id,rev,updated_at,size,deleted,seq FROM companion_docs WHERE user_id=? AND app=? AND doc_id=?", (uid, a, doc_id)).fetchone()
    return _meta(r)


@router.delete("/{app}/docs/{doc_id}")
def delete_doc(app: str, doc_id: str, base_rev: Optional[int] = Query(None, ge=0), user=Depends(get_current_user)):
    """Mezar taşı (90 gün; sonra silinir). base_rev verilirse sunucudaki rev ile eşleşmeli (409)."""
    a, uid = _ctx(app, user, "w")
    _doc_id(doc_id)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        r = conn.execute("SELECT rev,deleted FROM companion_docs WHERE user_id=? AND app=? AND doc_id=?", (uid, a, doc_id)).fetchone()
        if not r or r["deleted"]:
            raise api_error(404, "companion.doc_not_found", "Document not found")
        if base_rev is not None and base_rev != r["rev"]:
            raise api_error(409, "companion.rev_conflict", "The document changed on the server", rev=r["rev"])
        seq = conn.execute("SELECT COALESCE(MAX(seq),0)+1 FROM companion_docs WHERE user_id=? AND app=?", (uid, a)).fetchone()[0]
        conn.execute("UPDATE companion_docs SET rev=rev+1, body=NULL, size=0, deleted=1, deleted_at=datetime('now'), seq=?, updated_at=datetime('now') WHERE user_id=? AND app=? AND doc_id=?",
                     (seq, uid, a, doc_id))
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
