"""Eşlik (companion) uygulamalarda Google Play aboneliği: doğrulama, onay, hesaba bağlama, imzalı hak.

Hakkı yalnız bu dosya verir: istemci Google'dan aldığı purchaseToken'ı yollar, sunucu Google'a sorar, sonucu ES256 ile imzalar. Paket adı, ürün ve
anahtarların hepsi env'den; hiçbiri istemciden okunmaz, bu depoya yazılmaz. BILLING_ON=1 ve bütün değişkenler tamam değilse her uç 503 `billing.off`.
Google'a ulaşılamazsa 503 `billing.store_down`: "hak yok" ASLA dönülmez (ödemiş kullanıcı ağ hatasıyla paketini kaybetmesin).
Token ham hali yalnız DB'de (Google'a yeniden sormak için); loglara ve hata metinlerine yazılmaz.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from typing import Any, Optional
from urllib.parse import quote

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Body, Depends, Request
from pydantic import BaseModel, Field

from .auth import oauth2_scheme, verify_token
from .companion import apps
from .db import get_conn
from .errors import api_error

log = logging.getLogger("billing")
router = APIRouter(tags=["billing"])

API = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
SCOPE = "https://www.googleapis.com/auth/androidpublisher"
OFFLINE = 30 * 86400                 # imzalı hakkın internetsiz geçerliliği
MAX_INSTALLS, INSTALL_WINDOW = 10, 30 * 86400
LIMIT, WINDOW = 20, 60               # kurulum ve IP başına dakikada
EVENT_KEEP = 90 * 86400
RANK = {"free": 0, "premium": 1, "coach": 2}
RIGHTFUL = {"active", "grace", "canceled"}
REQUIRED = ("BILLING_PACKAGES", "BILLING_PRODUCTS", "BILLING_BUYER_SECRET", "BILLING_SIGN_KEY", "BILLING_SIGN_KID", "GOOGLE_PLAY_SERVICE_ACCOUNT")
_INSTALL_RX = re.compile(r"^[A-Za-z0-9_-]{43}$")
_TOKEN_RX = re.compile(r"^[A-Za-z0-9._~\-]{1,1024}$")
_hits: dict = {}
_lock = threading.Lock()
_google: dict = {"token": "", "exp": 0.0, "for": ""}
_certs: dict = {"keys": {}, "at": 0.0}
_state: dict = {"last_rtdn_at": None, "last_job_at": None, "last_error": None}


class StoreDown(Exception):
    """Google cevap vermedi ya da bizi tanımadı (yetki/ayar). Satın alma hakkında hiçbir şey söylemez."""


class NotValid(Exception):
    """Google bu token'ı tanımıyor ya da ürün bizim değil."""


# ── Ayarlar (her istekte env'den) ───────────────────────────────────────────
def _pairs(name: str) -> dict[str, str]:
    out = {}
    for part in os.environ.get(name, "").split(","):
        k, sep, v = part.partition("=")
        if sep and k.strip() and v.strip():
            out[k.strip()] = v.strip()
    return out


def packages() -> dict[str, str]:
    """{uygulama kimliği: Android paket adı}; yalnız COMPANION_APPS'te de olanlar."""
    known = apps()
    return {a: p for a, p in _pairs("BILLING_PACKAGES").items() if a in known}


def products() -> dict[str, str]:
    """{Google ürün kimliği: plan}; tanınmayan plan atlanır."""
    return {k: v for k, v in _pairs("BILLING_PRODUCTS").items() if v in RANK and v != "free"}


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _sign_key() -> ec.EllipticCurvePrivateKey:
    key = serialization.load_pem_private_key(os.environ.get("BILLING_SIGN_KEY", "").replace("\\n", "\n").strip().encode(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("BILLING_SIGN_KEY must be an EC P-256 key")
    return key


def _account() -> dict:
    raw = os.environ.get("GOOGLE_PLAY_SERVICE_ACCOUNT", "").strip()
    d = json.loads(raw if raw.startswith("{") else base64.b64decode(raw))
    if not d.get("client_email") or not d.get("private_key"):
        raise ValueError("service account is incomplete")
    return d


def problems() -> list[str]:
    """Eksik ya da okunamayan değişkenlerin ADLARI (değer asla)."""
    bad = [n for n in REQUIRED if not os.environ.get(n, "").strip()]
    checks = {"BILLING_PACKAGES": packages, "BILLING_PRODUCTS": products, "BILLING_SIGN_KEY": _sign_key, "GOOGLE_PLAY_SERVICE_ACCOUNT": _account}
    for n, f in checks.items():
        if n not in bad:
            try:
                ok = bool(f())
            except Exception:                              # noqa: BLE001  (hata metni anahtardan parça taşıyabilir)
                ok = False
            if not ok:
                bad.append(n)
    if "BILLING_BUYER_SECRET" not in bad and len(os.environ["BILLING_BUYER_SECRET"].strip()) < 32:
        bad.append("BILLING_BUYER_SECRET")
    return sorted(bad)


def enabled() -> bool:
    return _flag("BILLING_ON") and not problems()


def _off():
    return api_error(503, "billing.off", "Purchases are not available right now")


def _down():
    return api_error(503, "billing.store_down", "Google Play did not answer. Try again in a moment.", headers={"Retry-After": "60"})


# ── Google ──────────────────────────────────────────────────────────────────
def _http(method: str, url: str, **kw) -> httpx.Response:
    try:
        return httpx.request(method, url, timeout=12, **kw)
    except httpx.HTTPError as exc:
        raise StoreDown(type(exc).__name__) from None


def _access() -> str:
    acc = _account()
    now = time.time()
    with _lock:
        if _google["for"] == acc["client_email"] and _google["exp"] - 120 > now:
            return _google["token"]
    claim = {"iss": acc["client_email"], "scope": SCOPE, "aud": TOKEN_URL, "iat": int(now), "exp": int(now) + 3600}
    r = _http("POST", TOKEN_URL, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt.encode(claim, acc["private_key"], algorithm="RS256")})
    if r.status_code != 200:
        raise StoreDown(f"auth {r.status_code}")
    d = r.json()
    with _lock:
        _google.update(token=d["access_token"], exp=now + int(d.get("expires_in", 3600)), **{"for": acc["client_email"]})
    return d["access_token"]


def _call(method: str, path: str, **kw) -> httpx.Response:
    return _http(method, f"{API}/{path}", headers={"Authorization": f"Bearer {_access()}"}, **kw)


def _ts(v: Any) -> int:
    """RFC3339 → saniye; yoksa 0."""
    m = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?Z$", str(v or ""))
    return int((datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S") - datetime(1970, 1, 1)).total_seconds()) if m else 0


def fetch(app: str, token: str) -> dict:
    """Google'daki bugünkü durum. NotValid: tanımıyor / ürün bizim değil. StoreDown: cevap yok."""
    r = _call("GET", f"{packages()[app]}/purchases/subscriptionsv2/tokens/{quote(token, safe='')}")
    if r.status_code in (400, 404, 410):
        raise NotValid
    if r.status_code != 200:                                # 401/403: yetki bizim sorunumuz, kullanıcının hakkı hakkında bir şey demez
        raise StoreDown(f"get {r.status_code}")
    d, known = r.json(), products()
    items = [x for x in d.get("lineItems") or [] if x.get("productId") in known]
    if not items:
        raise NotValid
    it = max(items, key=lambda x: (RANK[known[x["productId"]]], _ts(x.get("expiryTime"))))
    until, now = _ts(it.get("expiryTime")), int(time.time())
    raw = str(d.get("subscriptionState") or "").replace("SUBSCRIPTION_STATE_", "")
    state = {"ACTIVE": "active", "IN_GRACE_PERIOD": "grace", "CANCELED": "canceled" if until > now else "expired", "ON_HOLD": "hold", "PAUSED": "paused",
             "PENDING": "pending", "PENDING_PURCHASE_CANCELED": "none", "EXPIRED": "expired"}.get(raw, "none")
    offer, out = it.get("offerDetails") or {}, d.get("outOfAppPurchaseContext") or {}
    return {"product": it["productId"], "plan": known[it["productId"]], "base_plan": offer.get("basePlanId"), "offer": offer.get("offerId"), "state": state, "until": until,
            "renews": bool((it.get("autoRenewingPlan") or {}).get("autoRenewEnabled")), "acked": d.get("acknowledgementState") == "ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED",
            "test": "testPurchase" in d, "buyer": (d.get("externalAccountIdentifiers") or {}).get("obfuscatedExternalAccountId") or "",
            "linked": d.get("linkedPurchaseToken") or "", "expired_token": out.get("expiredPurchaseToken") or ""}


def acknowledge(app: str, product: str, token: str) -> bool:
    try:
        r = _call("POST", f"{packages()[app]}/purchases/subscriptions/{quote(product, safe='')}/tokens/{quote(token, safe='')}:acknowledge", json={})
    except StoreDown as exc:
        _state["last_error"] = f"acknowledge: {exc}"
        return False
    if r.status_code >= 300:
        _state["last_error"] = f"acknowledge {r.status_code}"
        log.warning("billing: acknowledge failed with %s", r.status_code)
        return False
    return True


# ── Satın alma satırı ───────────────────────────────────────────────────────
def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def buyer_id(uid: int) -> str:
    return "a." + _b64(hmac.new(os.environ["BILLING_BUYER_SECRET"].strip().encode(), str(uid).encode(), hashlib.sha256).digest())


def _row(conn, th: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM billing_purchases WHERE token_hash=?", (th,)).fetchone()


def settle(app: str, token: str, uid: Optional[int] = None, bind: bool = False, voided: bool = False) -> bool:
    """Google'a sorar, satırı yazar, gerekiyorsa hesaba bağlar ve onaylar. Döner: bağlama başka hesap yüzünden reddedildi mi."""
    th = _h(token)
    try:
        g = fetch(app, token)
    except NotValid:                                         # bizde kayıtlıysa artık geçmez (bitişten 60 gün sonra Google unutur)
        with get_conn() as conn:
            conn.execute("UPDATE billing_purchases SET state='expired', renews=0, checked_at=? WHERE token_hash=? AND app=?", (int(time.time()), th, app))
        raise
    now, other = int(time.time()), False
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        old = _row(conn, th)
        if old and old["app"] != app:
            raise NotValid
        conn.execute("""INSERT INTO billing_purchases(token_hash,token,app,product_id,base_plan_id,offer_id,plan,state,until,renews,acknowledged,voided,is_test,checked_at,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(token_hash) DO UPDATE SET product_id=excluded.product_id, base_plan_id=excluded.base_plan_id, offer_id=excluded.offer_id, plan=excluded.plan,
                          state=excluded.state, until=excluded.until, renews=excluded.renews, acknowledged=MAX(acknowledged, excluded.acknowledged),
                          voided=MAX(voided, excluded.voided), is_test=excluded.is_test, checked_at=excluded.checked_at""",
                     (th, token, app, g["product"], g["base_plan"], g["offer"], g["plan"], g["state"], g["until"], int(g["renews"]), int(g["acked"]), int(voided), int(g["test"]), now, now))
        for prev, closes in ((g["linked"], True), (g["expired_token"], False)):       # bağ eski satırdan yenisine geçer; yerine geçilen satır kapanır
            p = _row(conn, _h(prev)) if prev and prev != token else None
            if p and p["app"] == app:
                conn.execute("UPDATE billing_purchases SET user_id=? WHERE token_hash=? AND user_id IS NULL", (p["user_id"], th))
                if closes:
                    conn.execute("UPDATE billing_purchases SET replaced_by=? WHERE token_hash=?", (th, p["token_hash"]))
        if uid is not None:
            mine, owner = buyer_id(uid), _row(conn, th)["user_id"]
            if owner is None:
                foreign = g["buyer"].startswith("a.") and not hmac.compare_digest(g["buyer"], mine)
                if foreign:
                    other = True
                elif bind or hmac.compare_digest(g["buyer"].encode(), mine.encode()):
                    conn.execute("UPDATE billing_purchases SET user_id=? WHERE token_hash=? AND user_id IS NULL", (uid, th))
            elif owner != uid:
                other = True
        due = g["state"] in RIGHTFUL and not _row(conn, th)["acknowledged"]
    if due and acknowledge(app, g["product"], token):
        with get_conn() as conn:
            conn.execute("UPDATE billing_purchases SET acknowledged=1 WHERE token_hash=?", (th,))
    return other


def _shown(r) -> str:
    return "revoked" if r["voided"] and r["state"] == "expired" else r["state"]


def _good(r, now: int) -> bool:
    return r["state"] in RIGHTFUL and not r["replaced_by"] and (r["state"] != "canceled" or r["until"] > now)


def _install_ok(conn, th: str, install: str, now: int) -> bool:
    """Aynı token son 30 günde çok fazla kurulumdaysa yenisine hak verilmez; eskiler çalışmayı sürdürür."""
    ih = _h(install)
    if not conn.execute("SELECT 1 FROM billing_installs WHERE token_hash=? AND install_hash=? AND seen_at>?", (th, ih, now - INSTALL_WINDOW)).fetchone():
        if conn.execute("SELECT COUNT(*) FROM billing_installs WHERE token_hash=? AND seen_at>?", (th, now - INSTALL_WINDOW)).fetchone()[0] >= MAX_INSTALLS:
            return False
    conn.execute("INSERT INTO billing_installs(token_hash,install_hash,seen_at) VALUES(?,?,?) ON CONFLICT(token_hash,install_hash) DO UPDATE SET seen_at=excluded.seen_at", (th, ih, now))
    return True


def sign_right(app: str, install: str, rows: list, now: int) -> str:
    good = [r for r in rows if _good(r, now)]
    best = max(good or [r for r in rows if not r["replaced_by"]], key=lambda r: (RANK[r["plan"]] if good else 0, r["until"]), default=None)
    on = bool(good)
    renews = on and bool(best["renews"])
    exp = now + OFFLINE if renews or not on else min(best["until"], now + OFFLINE)
    body = {"v": 1, "app": app, "sub": install, "plan": best["plan"] if on else "free", "state": _shown(best) if best else "none", "until": best["until"] if best else 0,
            "renews": renews, "bound": bool(best and best["user_id"] is not None), "test": bool(best and best["is_test"]), "iat": now, "exp": exp}
    return jwt.encode(body, _sign_key(), algorithm="ES256", headers={"kid": os.environ["BILLING_SIGN_KID"].strip()})


# ── Uçlar ───────────────────────────────────────────────────────────────────
def _rate(*keys: str) -> None:
    now, over = time.time(), False
    with _lock:
        for key in keys:
            h = [t for t in _hits.get(key, []) if now - t < WINDOW] + [now]
            _hits[key] = h
            over = over or len(h) > LIMIT
        if len(_hits) > 20000:
            for k in [k for k, v in _hits.items() if now - v[-1] >= WINDOW]:
                _hits.pop(k, None)
    if over:
        raise api_error(429, "companion.rate_limited", "Too many requests — slow down", headers={"Retry-After": str(WINDOW)})


class RightBody(BaseModel):
    install: str = Field(pattern=_INSTALL_RX.pattern)
    tokens: list[str] = Field(default_factory=list, max_length=5)
    bind: bool = False


@router.get("/api/companion/billing/keys")
def public_keys():
    """Hakkı imzalayan anahtarın AÇIK yarısı (SPKI). Satış kapalıyken de verilir: uygulama derlenmeden önce kopyalanır."""
    kid = os.environ.get("BILLING_SIGN_KID", "").strip()
    try:
        der = _sign_key().public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    except Exception:                                        # noqa: BLE001
        raise _off() from None
    if not kid:
        raise _off()
    return {"keys": {kid: _b64(der)}}


@router.post("/api/companion/{app}/billing/right")
def billing_right(app: str, body: RightBody, request: Request, token: str = Depends(oauth2_scheme)):
    """Satın alma, geri yükleme, yenileme ve açılış denetimi: hepsi bu uç; yinelenmesi zararsız."""
    from .main import client_ip
    a = (app or "").strip().lower()
    if a not in apps() or (_flag("BILLING_ON") and a not in packages()):
        raise api_error(404, "auth.unknown_app", "Unknown app")
    _rate("i:" + body.install, "ip:" + client_ip(request))
    if not enabled():
        raise _off()
    uid = int(verify_token(token)["sub"]) if token else None      # bozuk oturum 401: sessizce hesapsız sayılmaz
    refused, mine, now = [], [], int(time.time())
    try:
        for tok in dict.fromkeys(body.tokens):
            if not _TOKEN_RX.match(tok):
                refused.append({"token": tok, "code": "billing.not_valid"})
                continue
            try:
                other = settle(a, tok, uid, body.bind)
            except NotValid:
                refused.append({"token": tok, "code": "billing.not_valid"})
                continue
            if other:
                refused.append({"token": tok, "code": "billing.other_account"})
            with get_conn() as conn:
                conn.execute("BEGIN IMMEDIATE")
                ok = _install_ok(conn, _h(tok), body.install, now)
            if ok:
                mine.append(_h(tok))
            else:
                refused.append({"token": tok, "code": "billing.too_many"})
        own = []
        if uid is not None:
            with get_conn() as conn:                         # yalnız bu uygulamanınkiler: her uygulamanın aboneliği ayrı satılır
                own = [dict(r) for r in conn.execute("SELECT token_hash,token,app,state,until FROM billing_purchases WHERE user_id=? AND app=? AND replaced_by IS NULL", (uid, a)).fetchall()]
            for r in own:                                    # süresi geçmiş görünen satır yenilenmiş olabilir: imzalamadan önce sor
                if r["token_hash"] not in mine and r["state"] in RIGHTFUL and r["until"] <= now:
                    try:
                        settle(r["app"], r["token"])
                    except NotValid:
                        pass
    except StoreDown as exc:
        _state["last_error"] = f"right: {exc}"
        raise _down() from None
    with get_conn() as conn:
        rows = [r for r in (_row(conn, th) for th in dict.fromkeys([*mine, *(r["token_hash"] for r in own)])) if r]
    return {"right": sign_right(a, body.install, rows, now), "buyer": buyer_id(uid) if uid is not None else None, "refused": refused}


def _google_key(kid: str):
    """Google'ın imza anahtarı; bilinmeyen kid gelirse en çok 5 dakikada bir yeniden okunur."""
    now = time.time()
    with _lock:
        key, at = _certs["keys"].get(kid), _certs["at"]
    if key is not None and now - at < 6 * 3600:
        return key
    if key is None and now - at < 300:
        return None
    r = _http("GET", CERTS_URL)
    if r.status_code != 200:
        raise StoreDown(f"certs {r.status_code}")
    keys = {k["kid"]: jwt.PyJWK(k).key for k in r.json().get("keys", []) if k.get("kty") == "RSA"}
    with _lock:
        _certs.update(keys=keys, at=now)
    return keys.get(kid)


def _from_pubsub(request: Request) -> bool:
    aud, sender = os.environ.get("RTDN_AUDIENCE", "").strip(), os.environ.get("RTDN_SENDER", "").strip().lower()
    kind, _, raw = (request.headers.get("authorization") or "").partition(" ")
    if not aud or not sender or kind.lower() != "bearer" or not raw:
        return False
    try:
        key = _google_key(str(jwt.get_unverified_header(raw).get("kid") or ""))
        if key is None:
            return False
        c = jwt.decode(raw, key, algorithms=["RS256"], audience=aud, options={"require": ["exp", "iat", "aud", "iss"]})
    except jwt.PyJWTError:
        return False
    return c.get("iss") in ("https://accounts.google.com", "accounts.google.com") and c.get("email_verified") is True and str(c.get("email") or "").lower() == sender


@router.post("/api/billing/google/rtdn")
def google_notification(request: Request, body: Any = Body(None)):
    """Google'ın 'bir şey değişti' bildirimi. İçeriğine güvenilmez: yalnız token alınır, durum yeniden Google'a sorulur."""
    try:
        if not _from_pubsub(request):
            raise api_error(401, "billing.not_google", "Not allowed")
        if problems():
            raise _off()
        msg = body.get("message") if isinstance(body, dict) else None
        mid = str((msg or {}).get("messageId") or "")[:200] if isinstance(msg, dict) else ""
        try:
            note = json.loads(base64.b64decode(msg["data"]))
            app = {p: a for a, p in packages().items()}.get(note.get("packageName"))
        except (TypeError, KeyError, ValueError, AttributeError, binascii.Error):
            return {"ok": True, "skipped": "unreadable"}
        _state["last_rtdn_at"] = int(time.time())
        kind = next((k for k in ("subscriptionNotification", "voidedPurchaseNotification") if isinstance(note.get(k), dict)), None)
        tok = str(note[kind].get("purchaseToken") or "") if kind else ""
        if not app or not mid or not _TOKEN_RX.match(tok):
            return {"ok": True, "skipped": "nothing to do"}
        with get_conn() as conn:
            if conn.execute("SELECT 1 FROM billing_events WHERE message_id=?", (mid,)).fetchone():
                return {"ok": True, "skipped": "seen"}
        try:
            settle(app, tok, voided=kind == "voidedPurchaseNotification")
        except NotValid:
            pass
        with get_conn() as conn:                             # ancak iş bitince yazılır: yarıda kalırsa Pub/Sub yeniden yollar
            conn.execute("INSERT OR IGNORE INTO billing_events(message_id,type,token_hash,at) VALUES(?,?,?,?)", (mid, kind, _h(tok), int(time.time())))
        return {"ok": True}
    except StoreDown as exc:
        _state["last_error"] = f"rtdn: {exc}"
        raise _down() from None


# ── Zamanlanmış iş ──────────────────────────────────────────────────────────
def _again(rows) -> int:
    n = 0
    for r in rows:
        try:
            settle(r["app"], r["token"])
            n += 1
        except NotValid:
            pass
    return n


def hourly() -> int:
    """Onayı bekleyenler: 3 gün içinde onaylanmayan satın almayı Google iade eder."""
    with get_conn() as conn:
        rows = conn.execute("SELECT app,token FROM billing_purchases WHERE acknowledged=0 AND replaced_by IS NULL AND state IN ('active','grace','canceled','pending') LIMIT 500").fetchall()
    return _again([r for r in rows if r["app"] in packages()])


def daily() -> int:
    """Bildirim kaybolduysa yakalar: bitişi yaklaşan / yeni geçen satırlar ve iade listesi. Eski kayıtları temizler."""
    now = int(time.time())
    with get_conn() as conn:
        rows = conn.execute("""SELECT app,token FROM billing_purchases WHERE replaced_by IS NULL AND state NOT IN ('expired','none') AND until BETWEEN ? AND ? LIMIT 2000""",
                            (now - 65 * 86400, now + 86400)).fetchall()
    n = _again([r for r in rows if r["app"] in packages()])
    for app, pkg in packages().items():
        page = ""
        for _ in range(20):
            r = _call("GET", f"{pkg}/purchases/voidedpurchases", params={"type": 1, "startTime": (now - 3 * 86400) * 1000, **({"token": page} if page else {})})
            if r.status_code != 200:
                raise StoreDown(f"voided {r.status_code}")
            d = r.json()
            for v in d.get("voidedPurchases") or []:
                with get_conn() as conn:
                    known = _row(conn, _h(str(v.get("purchaseToken") or "")))
                if known and known["app"] == app and not known["voided"]:
                    try:
                        settle(app, known["token"], voided=True)
                    except NotValid:
                        pass
            page = (d.get("tokenPagination") or {}).get("nextPageToken") or ""
            if not page:
                break
    with get_conn() as conn:
        conn.execute("DELETE FROM billing_events WHERE at<?", (now - EVENT_KEEP,))
        conn.execute("DELETE FROM billing_installs WHERE seen_at<?", (now - EVENT_KEEP,))
    return n


def _worker() -> None:
    last_day = 0.0
    time.sleep(120)
    while True:
        try:
            if not problems():                               # satış kapatılsa bile satılmış olanlar izlenir
                hourly()
                if time.time() - last_day > 86400:
                    daily()
                    last_day = time.time()
                _state["last_job_at"] = int(time.time())
        except Exception as exc:                             # noqa: BLE001
            _state["last_error"] = f"job: {type(exc).__name__}"
        time.sleep(3600)


def start() -> None:
    threading.Thread(target=_worker, daemon=True, name="billing").start()


def health() -> dict:
    """sync-health için. Herkese açık uç: satış sayısı ya da değer YOK, yalnız eksik değişken adları."""
    bad = problems()
    return {"on": enabled(), "switch": _flag("BILLING_ON"), "missing": bad, "rtdn_ready": bool(os.environ.get("RTDN_AUDIENCE") and os.environ.get("RTDN_SENDER")), **_state}


def export_purchases(conn, uid: int) -> list[dict]:
    """Veri dışa aktarımı: hesaba bağlı abonelikler (token hariç)."""
    return [dict(r) for r in conn.execute("SELECT app,product_id,base_plan_id,offer_id,plan,state,until,renews,is_test,created_at FROM billing_purchases WHERE user_id=? ORDER BY created_at LIMIT 500", (uid,)).fetchall()]
