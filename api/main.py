"""
NBA Arketip API — FastAPI backend
Parquet dosyalarını okuyup JSON olarak sunar.
"""

import sys, json, os, re, time, logging, secrets, unicodedata, hashlib, hmac
from pathlib import Path
from functools import lru_cache
from typing import Optional
from email.utils import parseaddr
from datetime import datetime, timedelta

import httpx
import pandas as pd
import numpy as np
from fastapi import FastAPI, Query, HTTPException, Request, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, PlainTextResponse, JSONResponse, Response

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

ROOT = Path(__file__).resolve().parent.parent
# Render disk mount path override (env var DATA_DIR ile dışarıdan ayarlanabilir)
DATA = Path(os.environ.get("DATA_DIR", str(ROOT / "data")))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "config"))

# Güncel NBA sezonu + sezon dosyalarının yeri (volume önce, sonra repo).
from . import season_data

from signatures import COMPONENT_SIGNATURES, CORE_NOUNS, MODIFIER_TAGS, POSITION_COMPONENTS
from roles import ROLE_SLOTS, compute_role_vec

COMP_COLS = CORE_NOUNS        # uyum hesabı sadece core noun
ALL_COMP_COLS = CORE_NOUNS + MODIFIER_TAGS
CORE      = CORE_NOUNS        # geriye dönük alias

IS_PROD   = (os.environ.get("RENDER") == "true"
             or os.environ.get("RAILWAY_ENVIRONMENT") is not None
             or os.environ.get("IS_PROD") == "true")

# Canlıda /docs, /redoc, /openapi.json kapalı: tüm endpoint haritasını
# herkese sunmanın faydası yok (2026-09 güvenlik). Yerelde açık.
class _RedactSecrets(logging.Filter):
    """Uvicorn erişim/bağlantı satırlarındaki sırları maskeler.

    WebSocket'ler JWT'yi URL'de taşıyor (?token=...) ve uvicorn bağlantı
    satırına sorgu dizesini de yazıyor; şifre sıfırlama bağlantısı
    (/reset-password?token=...) ve mobil giriş kodu (?code=...) da erişim
    loguna düşüyordu. Loga erişen herkes oturum çalabilirdi."""
    _rx = re.compile(r"((?:^|[?&])(?:token|ticket|code|credential)=)[^&\s\"']+", re.I)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._rx.sub(r"\1***", record.msg)
        if record.args:
            record.args = tuple(self._rx.sub(r"\1***", a) if isinstance(a, str) else a
                                for a in (record.args if isinstance(record.args, tuple) else (record.args,)))
        return True


for _log_name in ("uvicorn.access", "uvicorn.error"):
    logging.getLogger(_log_name).addFilter(_RedactSecrets())

app = FastAPI(title="NBA Arketip API", version="1.0.0",
              docs_url=None if IS_PROD else "/docs",
              redoc_url=None if IS_PROD else "/redoc",
              openapi_url=None if IS_PROD else "/openapi.json")

# Tüm unhandled exception'ları JSON olarak döndür (Starlette'in plain-text 500'ünü geç)
import traceback as _tb
@app.exception_handler(Exception)
async def _json_500(request: Request, exc: Exception):
    logging.error(f"Unhandled exception: {type(exc).__name__}: {exc}\n{_tb.format_exc()}")
    # Prod'da exception tipi/mesajını (dosya yolu, kolon adı vb. sızdırabilir)
    # istemciye döndürme — sadece dev'de debug kolaylığı için detaylı kalsın.
    # Mesaj istemcide AYNEN gosteriliyor (rankitApi: errorBody.detail) ve
    # kullaniciya gorunen metin Ingilizce (CLAUDE.md).
    detail = f"{type(exc).__name__}: {exc}" if not IS_PROD else "Something went wrong on our side. Try again in a moment."
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(status_code=500, content={"detail": detail, **({"request_id": rid} if rid else {})},
                        headers={"X-Request-Id": rid} if rid else None)

# ─── Middleware ────────────────────────────────────────────────────────────────

SMTP_FROM        = os.environ.get("SMTP_FROM", "")
BREVO_API_KEY    = os.environ.get("BREVO_API_KEY", "")
SITE_URL         = os.environ.get("SITE_URL", "https://nba-archetype.onrender.com")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
MOBILE_ORIGINS   = [x.strip() for x in os.environ.get(
    "MOBILE_ORIGINS", "http://localhost,https://localhost,capacitor://localhost"
).split(",") if x.strip()]
# Canlıda eksik ayar: siteyi düşürmek yerine loga bağır. SITE_URL yoksa
# sıfırlama bağlantıları eski onrender adresine gider (o alan adı başkasının
# eline geçerse token'lar ona akar); GOOGLE_CLIENT_ID yoksa Google girişi kapalı.
if IS_PROD:
    for _k in ("SITE_URL", "GOOGLE_CLIENT_ID", "BREVO_API_KEY"):
        if not os.environ.get(_k):
            logging.warning("%s is not set in production", _k)

# Railway'in outbound SMTP portlarını (587/2525 dahil) engellediği gözlemlendi
# (bağlantı timeout ile ölüyordu) — bu yüzden SMTP yerine Brevo'nun HTTPS
# transactional email API'si kullanılıyor; normal bir HTTPS isteği olduğu için
# port engeline takılmıyor (Google tokeninfo çağrısı da aynı şekilde çalışıyor).
def _send_email(to: str, subject: str, html: str, attachments: Optional[list] = None):
    """attachments: [{"name": "x.json", "content": "<base64>"}] (Brevo biçimi) — veri dışa aktarma e-postası kullanır."""
    if not BREVO_API_KEY:
        logging.warning("BREVO_API_KEY not configured — skipping email to %s", to)
        return
    from_name, from_email = parseaddr(SMTP_FROM)
    payload = {
        "sender": {"name": from_name or "Primary Arch", "email": from_email or SMTP_FROM},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": html,
    }
    if attachments:
        payload["attachment"] = attachments
    try:
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": BREVO_API_KEY, "Content-Type": "application/json"},
            json=payload,
            timeout=30 if attachments else 10,
        )
        resp.raise_for_status()
    except Exception as e:
        logging.error("Email send failed: %s", e)

app.add_middleware(GZipMiddleware, minimum_size=1000)

# CORS en DIŞTA kayıtlı — aşağıda, http middleware'lerinden SONRA (bkz. not).

# Çok-oyunculu draft odaları (oda REST + WebSocket) — api/game_ws.py
from .game_ws import router as _game_ws_router
app.include_router(_game_ws_router)

# Futbol oda ici canli draft (WebSocket) — api/football_ws.py
# Basketbolun game_ws'iyle ayni gerekce: iki cihazda sira/havuz/gecerlilik
# kararlari sunucunun olmali. Kurallar src/football/draft_rules.py'de.
from .football_ws import router as _football_ws_router
app.include_router(_football_ws_router)

# RankIt Android yayinlari (APK deposu + dagitim) — api/rankit_releases.py
from .rankit_releases import router as _rankit_releases_router
app.include_router(_rankit_releases_router)

# RankIt sosyal mac gunlugu - scouting/oyun API'lerinden bagimsiz router.
from .rankit import router as _rankit_router
app.include_router(_rankit_router)

# Basketbol fantezi (Yahoo formatları) — api/fantasy.py, plan: docs/FANTASY_PLAN.md
from .fantasy import router as _fantasy_router
app.include_router(_fantasy_router)

# Guess — sezon öncesi tahmin odaları (link ile paylaşım) — api/guess.py
from .guess import router as _guess_router
app.include_router(_guess_router)

# Güvenlik header'ları
# CSP önce YALNIZ RAPOR modunda (hiçbir şeyi engellemez): ihlaller
# /api/csp-report'a düşer, bir süre izlenip temizlenince zorunlu yapılır.
# Kaynaklar: Google Sign-In, Google Fonts, Cloudinary (admin yükleme),
# görseller (NBA CDN, Cloudinary, ...) https üzerinden.
_WS_ORIGIN = SITE_URL.replace("https://", "wss://").replace("http://", "ws://").rstrip("/")
_CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://accounts.google.com/gsi/client",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com/gsi/style",
    "font-src 'self' data: https://fonts.gstatic.com",
    "img-src 'self' data: blob: https:",
    f"connect-src 'self' {_WS_ORIGIN} https://accounts.google.com https://api.cloudinary.com",
    "frame-src https://accounts.google.com",
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "report-uri /api/csp-report",
])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    if IS_PROD:
        # includeSubDomains YOK: alt alan adlarının hepsinin https olduğu teyit edilmedi
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Content-Security-Policy-Report-Only"] = _CSP
    return response

# Request loglama (yavaş endpoint tespiti)
@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    ms = int((time.perf_counter() - t0) * 1000)
    if ms > 500:
        logging.warning(f"[{getattr(request.state, 'request_id', '-')}] SLOW {request.method} {request.url.path} {ms}ms")
    elif request.url.path.startswith("/api"):
        logging.info(f"[{getattr(request.state, 'request_id', '-')}] {request.method} {request.url.path} {response.status_code} {ms}ms")
    return response

# ─── In-process response cache ────────────────────────────────────────────────
import hashlib, threading
_RESP_CACHE: dict = {}          # key → (ts, body)
_CACHE_TTL  = 300               # 5 dakika
_CACHE_LOCK = threading.Lock()
_CACHE_MAX  = 200               # maksimum entry

def _cache_key(path: str, params: dict) -> str:
    raw = path + "|" + json.dumps(params, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()

def cache_get(key: str):
    with _CACHE_LOCK:
        entry = _RESP_CACHE.get(key)
        if entry and (time.time() - entry[0]) < _CACHE_TTL:
            return entry[1]
        if entry:
            del _RESP_CACHE[key]
    return None

def cache_set(key: str, value):
    with _CACHE_LOCK:
        if len(_RESP_CACHE) >= _CACHE_MAX:
            oldest = min(_RESP_CACHE, key=lambda k: _RESP_CACHE[k][0])
            del _RESP_CACHE[oldest]
        _RESP_CACHE[key] = (time.time(), value)

# ─── Rate limiter (IP başına) ──────────────────────────────────────────────────
_RL: dict = {}   # ip → [timestamps]
_RL_LOCK = threading.Lock()
RL_WINDOW = 60   # saniye
RL_LIMIT  = 120  # istek / pencere

RL_MAX_KEYS = 20_000  # sahte IP yağmurunda sözlük sınırsız büyümesin

# Cloudflare'in yayınladığı çıkış aralıkları (https://www.cloudflare.com/ips/).
import ipaddress as _ipaddress
_CF_NETS = [_ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22",
    "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20",
    "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32",
    "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32",
)]


def _is_cloudflare(ip: str) -> bool:
    try:
        addr = _ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in _CF_NETS)


def client_ip(request: Request) -> str:
    """İstemcinin gerçek IP'si, sahtelenemeyen kaynaktan.

    Zincir: istemci → Cloudflare (primaryarch.net) → Railway kenarı → uygulama.
    X-Forwarded-For'un SOLU istemcinin kendi yazdığıdır — önceden oradan
    okunuyordu, her istekte başka IP yazan sınıra hiç takılmıyordu. En SAĞDAKİ
    değeri Railway ekler: Railway'e bağlanan adres. O bir Cloudflare adresiyse
    gerçek istemci CF-Connecting-IP'dedir; değilse (Railway adresine doğrudan
    gelinmiş) istemci o adresin kendisidir ve CF başlığına güvenilmez.
    Canlıda doğrulamak için: GET /api/admin/request-ip.
    """
    xff = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    peer = xff[-1] if xff else (request.client.host if request.client else "unknown")
    cf = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf and _is_cloudflare(peer):
        return cf
    return peer


def _check_rate(ip: str) -> bool:
    now = time.time()
    with _RL_LOCK:
        hits = [t for t in _RL.get(ip, []) if now - t < RL_WINDOW]
        hits.append(now)
        _RL[ip] = hits
        if len(_RL) > RL_MAX_KEYS:
            for k in [k for k, v in _RL.items() if not v or now - v[-1] >= RL_WINDOW]:
                _RL.pop(k, None)
        return len(hits) > RL_LIMIT

@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.url.path.startswith("/api"):
        ip = client_ip(request)
        if _check_rate(ip):
            return JSONResponse({"detail": "Too many requests"}, status_code=429,
                                headers={"Retry-After": str(RL_WINDOW)})
    return await call_next(request)


# ── Bakım sinyali (UI v3 B5) ─────────────────────────────────────────────────
# MAINTENANCE_MODE=1 iken /api/* 503 + Retry-After + Date döner (health, meta ve CSP raporu hariç: meta bayrağı da taşır).
# Süre MAINTENANCE_RETRY_AFTER (sn, varsayılan 600). Ortam değişkeni her istekte okunur: yeniden başlatma gerekmez.
_MAINT_EXEMPT = ("/api/health", "/api/meta", "/api/csp-report")


def _maintenance() -> tuple[bool, int]:
    if os.environ.get("MAINTENANCE_MODE", "").strip().lower() not in ("1", "true", "yes", "on"):
        return False, 0
    try:
        return True, max(int(os.environ.get("MAINTENANCE_RETRY_AFTER", "600")), 1)
    except ValueError:
        return True, 600


@app.middleware("http")
async def maintenance_gate(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api") and path not in _MAINT_EXEMPT and request.method != "OPTIONS":
        on, retry = _maintenance()
        if on:
            from email.utils import formatdate
            return JSONResponse({"detail": "Primary Arch is down for maintenance. We will be back shortly."}, status_code=503,
                                headers={"Retry-After": str(retry), "Date": formatdate(usegmt=True)})
    return await call_next(request)


# ── İstek kimliği (UI v3 B6) ─────────────────────────────────────────────────
# Her yanıta X-Request-Id; istemcinin geçerli bir kimliği varsa o korunur. Yakalanmamış hata da kimliği taşır
# (500 sayfası "Ref ..." satırı) ve loga aynı kimlikle düşer. Diğer http middleware'lerin DIŞINDA: 429 / 503 de kimlik alır.
_RID_RX = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


@app.middleware("http")
async def request_id(request: Request, call_next):
    rid = request.headers.get("x-request-id", "")
    if not _RID_RX.match(rid):
        rid = secrets.token_hex(8)
    request.state.request_id = rid
    try:
        response = await call_next(request)
    except Exception as exc:    # noqa: BLE001 — Starlette'in en dış 500 işleyicisi middleware'lerden sonra çalışır, kimliği kaybederdi
        response = await _json_500(request, exc)
    response.headers["X-Request-Id"] = rid
    return response


# CORS en dışta olmalı: Starlette'te en SON eklenen middleware en dıştakidir.
# Önceden CORS bu http middleware'lerinden önce ekleniyordu, yani rate
# limiter'ın 429'u CORS'tan geçmeden dönüyordu — başlıksız. Site API'ye aynı
# kökenden gittiği için etkilenmiyordu; RankIt uygulaması (https://localhost,
# çapraz köken) 429'u OKUYAMIYOR, "ağ hatası" görüyordu: Rewrite History'nin
# 29 takımlık lig kurulumu (leagueSim.js 429'da Retry-After kadar bekleyip
# yeniden dener) uygulamada hiç yeniden denemeden düşüyordu (2026-09-26,
# Games by Primary Arch uçtan uca testinde yakalandı). Yan fayda: tarayıcının
# preflight (OPTIONS) istekleri artık rate limit sayacına girmeden cevaplanır.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys([SITE_URL, *MOBILE_ORIGINS])) if IS_PROD else ["*"],
    allow_methods=["GET", "POST", "DELETE", "PUT", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
    # Çapraz köken istemci (RankIt uygulaması) bakım süresini ve hata kimliğini okuyabilsin
    expose_headers=["X-Request-Id", "Retry-After", "Date"],
)


# ─── İsim eşleştirme: aksan/büyük-küçük harf duyarsız ──────────────────────────
# Önceden her endpoint kendi .str.lower()==/​.str.contains(case=False) çiftini
# yazıyordu, hiçbiri aksan temizlemiyordu — "Jokic" yazan kullanıcı "Jokić"i
# bulamıyordu (4 ligde de, tüm /players/{name}/scores + comparables + similar
# endpoint'lerinde). Tek noktadan normalize edilip her çağrı noktasında kullanılır.

def _fold(s) -> str:
    """Aksan/diakritik temizle + küçük harfe çevir (NFKD + combining-mark strip)."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def _match_player(df: pd.DataFrame, query: str, col: str = "PLAYER_NAME") -> pd.DataFrame:
    """Oyuncu adı eşleştirme: önce tam eşleşme, sonra substring — ikisi de
    aksan + büyük/küçük harf duyarsız. Boş sonuç için df.iloc[0:0] döner."""
    if col not in df.columns or not query:
        return df.iloc[0:0]
    folded = df[col].map(_fold)
    q = _fold(query)
    exact = df[folded == q]
    if not exact.empty:
        return exact
    return df[folded.str.contains(q, na=False, regex=False)]


def _search_player(df: pd.DataFrame, query: str, col: str = "PLAYER_NAME") -> pd.DataFrame:
    """Canlı arama kutusu filtresi (liste endpoint'leri) — substring, aksan/harf duyarsız."""
    if col not in df.columns or not query:
        return df
    q = _fold(query)
    return df[df[col].map(_fold).str.contains(q, na=False, regex=False)]


# ─── Cache: parquet dosyalarını bir kez yükle ──────────────────────────────────

def _fill_position_from_components(df: pd.DataFrame) -> pd.DataFrame:
    """Historical parquet'ta POSITION NaN ise:
    1. BBref position_lookup.parquet'ten gerçek pozisyonu al (build_position_lookup.py çıktısı)
    2. Yoksa Center/Big/Forward/Guard/Wing boolean kolonlarından + istatistiklerden tahmin et."""
    if "POSITION" not in df.columns:
        df = df.copy()
        df["POSITION"] = ""
    mask = df["POSITION"].isna() | (df["POSITION"].astype(str).str.strip() == "")
    if not mask.any():
        return df

    # --- Adım 1: BBref lookup ---
    lkp = _load_position_lookup()
    if not lkp.empty and "SEASON" in df.columns:
        lkp_idx = lkp.set_index(["PLAYER_NAME", "SEASON"])
        def _from_lookup(row):
            key = (row["PLAYER_NAME"], row["SEASON"])
            if key in lkp_idx.index:
                pos = lkp_idx.loc[key, "POS_PRIMARY"]
                if isinstance(pos, pd.Series):
                    pos = pos.iloc[0]
                return str(pos) if pos else ""
            # Sezon bağımsız: oyuncunun en sık görülen pozisyonu
            sub = lkp[lkp["PLAYER_NAME"] == row["PLAYER_NAME"]]
            if not sub.empty:
                mode = sub["POS_PRIMARY"].mode()
                return str(mode.iloc[0]) if not mode.empty else ""
            return ""
        df = df.copy()
        df.loc[mask, "POSITION"] = df[mask].apply(_from_lookup, axis=1)
        # POS_SECONDARY ekle (BBref'ten)
        if "POS_SECONDARY" not in df.columns:
            df["POS_SECONDARY"] = ""
        def _sec_from_lookup(row):
            if not lkp.empty:
                key = (row["PLAYER_NAME"], row.get("SEASON", ""))
                if key in lkp_idx.index:
                    sec = lkp_idx.loc[key, "POS_SECONDARY"]
                    if isinstance(sec, pd.Series):
                        sec = sec.iloc[0]
                    return str(sec) if sec else ""
            return ""
        df["POS_SECONDARY"] = df.apply(_sec_from_lookup, axis=1)
        # Hâlâ boş kalanlar → stat inference'a düş
        mask = df["POSITION"].isna() | (df["POSITION"].astype(str).str.strip() == "")
        if not mask.any():
            return df

    def _n(row, col):
        try: return float(row.get(col) or 0)
        except: return 0.0

    def _b(row, col):
        v = row.get(col)
        return bool(v) if v is not None else False

    def _infer(row):
        reb = _n(row, "REB"); ast = _n(row, "AST"); blk = _n(row, "BLK")
        arch = str(row.get("primary_arch") or "")

        # 1. Boolean kolon kontrolü (engine çıktısı)
        if _b(row, "Center") or (reb >= 8.5 and blk >= 1.2):
            return "C"
        if _b(row, "Big") or (reb >= 7.5 and blk >= 0.5):
            return "PF"
        if _b(row, "Forward"):
            return "PF" if reb >= 6.5 else "SF"
        if _b(row, "Guard"):
            return "PG" if ast >= 6.5 else "SG"
        if _b(row, "Wing"):
            return "SG" if ast >= 4.0 and reb < 5.0 else "SF"

        # 2. Stat + arketip tabanlı fallback (tüm booleans False)
        # Yüksek AST her şeyden önce: Simmons, Magic gibi point-forward/PG
        if ast >= 7.5:
            return "PG"
        # Dominant rim presence
        if reb >= 9.0:
            return "C"
        if reb >= 7.5 and blk >= 1.0:
            return "PF"
        # Guard arketipi + yeterli AST → PG (Fox, Trae tipi)
        if arch in ("Initiator",):
            return "PG"
        if arch in ("Engine", "Ecosystem", "Hub", "Creator") and ast >= 5.0 and reb < 5.5:
            return "PG"
        # Genel PG eşiği
        if ast >= 6.5 and reb < 6.0:
            return "PG"
        # Big man
        if reb >= 6.5 and ast < 5.0:
            return "PF"
        if reb >= 5.0 and ast < 4.0:
            return "SF"
        # Scoring guard
        if ast >= 4.0 and reb < 4.5:
            return "SG"
        return "SF"

    df = df.copy()
    df.loc[mask, "POSITION"] = df[mask].apply(_infer, axis=1)
    return df


def _confidence_margin(gp: int) -> float:
    """GP'ye göre skor güven aralığı. GP≥70→0.02, GP=35→~0.08, GP=1→0.14."""
    return round(max(0.02, min(0.15, 0.12 * (1 - min(gp, 70) / 70))), 3)


def _assign_pos5(df: pd.DataFrame) -> pd.Series:
    """
    POSITION string → birincil PG/SG/SF/PF/C.
    Boy heuristiği KULLANILMAZ — API'nin position designation'ı öncelikli.
    Listedeki ilk kelime birincil rolü gösterir (ör. "Forward-Center" → PF).

      Center            → C
      Center-Forward    → C  (Center birincil)
      Forward-Center    → PF (Forward birincil, ama paint oyuncusu)
      Forward           → PF (REB≥6.5) veya SF
      Forward-Guard     → SF (forward leaning)
      Guard-Forward     → SG (REB≥5.0) veya SF → SG
      Guard             → PG (AST≥5.0) veya SG
    """
    def _s(col, default=""):
        return df[col].fillna(default) if col in df.columns else pd.Series([default]*len(df), index=df.index)
    def _n(col):
        return pd.to_numeric(_s(col, 0), errors="coerce").fillna(0)
    pos = _s("POSITION","").str.strip()
    ast = _n("AST"); reb = _n("REB")

    result = []
    for p, a, r in zip(pos, ast, reb):
        pu = p.upper().strip()
        # --- BBR kısa kodları (C, PG, SG, SF, PF, PG-SG, vb.) ---
        if pu in ("C",):
            result.append("C")
        elif pu in ("PG",):
            result.append("PG")
        elif pu in ("SG",):
            result.append("SG")
        elif pu in ("SF",):
            result.append("SF")
        elif pu in ("PF",):
            result.append("PF")
        elif pu in ("PG-SG",):
            # BBref PG-SG: PG birincil — yüksek eşik ile gerçek playmaker'ları seç
            result.append("PG" if a >= 6.5 else "SG")
        elif pu in ("SG-PG",):
            # BBref SG-PG: SG birincil — sadece çok yüksek AST'ta PG ver
            result.append("PG" if a >= 7.5 else "SG")
        elif pu in ("SG-SF", "SF-SG"):
            result.append("SF" if r >= 5.0 else "SG")
        elif pu in ("SF-PF", "PF-SF"):
            result.append("PF" if r >= 6.5 else "SF")
        elif pu in ("PF-C", "C-PF"):
            result.append("C" if r >= 8.5 else "PF")
        # --- nba_api uzun string'leri (fallback) ---
        elif "CENTER-FORWARD" in pu or pu in ("CENTER",):
            result.append("C")
        elif "FORWARD-CENTER" in pu:
            result.append("PF")
        elif "FORWARD-GUARD" in pu:
            result.append("SF")
        elif "GUARD-FORWARD" in pu:
            result.append("SF" if r >= 5.0 else "SG")
        elif "FORWARD" in pu:
            result.append("PF" if r >= 6.5 else "SF")
        elif "GUARD" in pu:
            # nba_api "Guard": gerçek playmaker eşiği daha yüksek tutulur
            result.append("PG" if a >= 6.5 else "SG")
        else:
            result.append("SF")
    return pd.Series(result, index=df.index)


def _assign_secondary_pos(df: pd.DataFrame, primary: pd.Series) -> pd.Series:
    """Primary pozisyona göre ikincil mevki atar."""
    def _n(col):
        s = df[col] if col in df.columns else pd.Series([0.0]*len(df), index=df.index)
        return pd.to_numeric(s, errors="coerce").fillna(0)
    pos = df["POSITION"].fillna("").str.strip() if "POSITION" in df.columns else pd.Series([""] * len(df), index=df.index)
    ast = _n("AST"); reb = _n("REB"); blk = _n("BLK"); ht = _n("PLAYER_HEIGHT_INCHES")

    _next = {"PG": "SG", "SG": "PG", "SF": "PF", "PF": "C", "C": "PF"}
    result = []
    for p1, p, a, r, b, h in zip(primary, pos, ast, reb, blk, ht):
        pu = p.upper()
        if p1 == "PG":
            result.append("SG" if a < 6.5 else "SG")
        elif p1 == "SG":
            result.append("PG" if a >= 4.0 else "SF")
        elif p1 == "SF":
            result.append("PF" if r >= 5.0 else "SG")
        elif p1 == "PF":
            result.append("C" if (b >= 1.0 or h >= 80) else "SF")
        elif p1 == "C":
            result.append("PF" if a >= 3.0 else "PF")
        else:
            result.append(_next.get(p1, "SF"))
    return pd.Series(result, index=df.index)


def _assign_tertiary_pos(primary: pd.Series, secondary: pd.Series) -> pd.Series:
    """Birincil ve ikincil dışındaki en yakın üçüncül mevki."""
    order = ["PG", "SG", "SF", "PF", "C"]
    result = []
    for p1, p2 in zip(primary, secondary):
        for p in order:
            if p not in (p1, p2):
                result.append(p)
                break
        else:
            result.append("SF")
    return pd.Series(result, index=primary.index)


# Parquet mtime izleme: dosya değişince cache otomatik temizlenir
_SCORES_MTIME: float = 0.0
_HIST_MTIME:   float = 0.0


def _load_scores() -> pd.DataFrame:
    """Güncel NBA sezonunun skor tablosu. Sezon ve dosya yeri season_data'dan:
    yeni sezonun verisi volume'a yazılınca ya da dosya değişince önbellek
    anahtarı (yol, mtime) değiştiği için kendiliğinden yeniden okunur."""
    season = season_data.current_season()
    p = season_data.season_file(season, "player_scores")
    if not p.exists():
        raise FileNotFoundError("player_scores bulunamadı — önce export_excel.py çalıştır")
    return _load_scores_cached(season, str(p), p.stat().st_mtime)


@lru_cache(maxsize=2)
def _load_scores_cached(season: str, path: str, _mtime: float) -> pd.DataFrame:
    df = pd.read_parquet(path)
    score_cols = [c for c in df.columns if c.startswith("score_")]
    df[score_cols] = df[score_cols].fillna(0)
    df["POS5"]           = _assign_pos5(df)
    df["POS5_SECONDARY"] = _assign_secondary_pos(df, df["POS5"])
    df["POS5_TERTIARY"]  = _assign_tertiary_pos(df["POS5"], df["POS5_SECONDARY"])
    # Eksik stat'ları Base parquet'ten tamamla — bu dosya .gitignore allowlist'inde
    # DEĞİL, yani deploy'da hiç yok (bkz. scripts/check_data_allowlist.py çıktısı).
    # FGA artık build_score_table() çıktısına doğrudan kopyalanıyor (score_compat.py),
    # bu yüzden bu blok prod'da artık no-op — sadece yerel/eski parquet'lerde
    # eksik bir kolon varsa diye güvenlik ağı olarak bırakıldı.
    base_p = season_data.season_file(season, "player_Base")
    if base_p.exists():
        try:
            base = pd.read_parquet(base_p)
            want = ["PLAYER_ID","FGA","FG_PCT","FG3A","FG3_PCT","STL","BLK"]
            merge_cols = ["PLAYER_ID"] + [c for c in want[1:] if c in base.columns and c not in df.columns]
            if len(merge_cols) > 1:
                df = df.merge(base[merge_cols], on="PLAYER_ID", how="left")
        except Exception:
            pass

    # is_versatile/versatility_score — src/versatility.py'nin çıktısı (2026-07
    # canlı score_X'ten türetilir, önceden bayat/kopuk bir Aşama-3 boolean
    # pipeline'ına bağlıydı). game/awards.js isVersatile() bu bayrağı score_
    # All-Around fallback'inden ÖNCE tercih ediyor.
    versatility_p = season_data.season_file(season, "versatility")
    if versatility_p.exists():
        try:
            vers = pd.read_parquet(versatility_p)
            want = ["PLAYER_ID", "is_versatile", "versatility_score", "versatility_tier"]
            merge_cols = [c for c in want if c in vers.columns]
            if "PLAYER_ID" in merge_cols and len(merge_cols) > 1:
                df = df.merge(vers[merge_cols], on="PLAYER_ID", how="left")
        except Exception:
            pass

    # Lig içi overall percentile + tier (runtime'da hesaplanır, parquet'e yazılmaz)
    if "overall_score" in df.columns:
        ranked = df["overall_score"].dropna()
        if len(ranked) > 0:
            df["overall_pct"] = (df["overall_score"]
                                 .rank(pct=True, na_option="keep")
                                 .round(3))
            # Tier: ligin en iyisi yukarıda
            # Elite = top 10%  (pct >= 0.90)
            # Star   = top 25% (pct >= 0.75)
            # Starter= top 50% (pct >= 0.50)
            # Role   = geri kalan (pct < 0.50, overall_score mevcut)
            def _tier(pct):
                if pd.isna(pct):
                    return ""
                if pct >= 0.90: return "Elite"
                if pct >= 0.75: return "Star"
                if pct >= 0.50: return "Starter"
                return "Role Player"
            df["overall_tier"] = df["overall_pct"].apply(_tier)

    return df


@lru_cache(maxsize=16)
def _load_scores_for_season(season: str) -> pd.DataFrame | None:
    """_load_scores()'un (sabit '2025-26') genellenmiş hali — 2026-07'de
    tracking-era tarihsel sezonları (2013-14+) da canlı sezonla AYNI zengin
    percentile/score_compat.py yolundan geçirme genişlemesi için eklendi
    (bkz. src/fetch_data.py fetch_full_season, src/fetch_bref_positions.py
    sezon-parametreli hale getirilmesi). Yalnızca get_historical() kullanır.
    Dosya yoksa None döner — o sezon eski boolean historical__labeled.parquet
    yoluna düşmeye devam eder (bkz. çağıran kod)."""
    p = season_data.season_file(season, "player_scores")
    if not p.exists():
        return None
    df = pd.read_parquet(p)
    score_cols = [c for c in df.columns if c.startswith("score_")]
    df[score_cols] = df[score_cols].fillna(0)
    df["POS5"]           = _assign_pos5(df)
    df["POS5_SECONDARY"] = _assign_secondary_pos(df, df["POS5"])
    df["POS5_TERTIARY"]  = _assign_tertiary_pos(df["POS5"], df["POS5_SECONDARY"])
    if "overall_score" in df.columns:
        ranked = df["overall_score"].dropna()
        if len(ranked) > 0:
            df["overall_pct"] = df["overall_score"].rank(pct=True, na_option="keep").round(3)
            def _tier(pct):
                if pd.isna(pct): return ""
                if pct >= 0.90: return "Elite"
                if pct >= 0.75: return "Star"
                if pct >= 0.50: return "Starter"
                return "Role Player"
            df["overall_tier"] = df["overall_pct"].apply(_tier)
    return df


# Eski çağıranlar (_auto_invalidate, apply-corrections, bakım modu) cache_clear() kullanıyor.
_load_scores.cache_clear = _load_scores_cached.cache_clear


def _season_scores(season: str) -> pd.DataFrame | None:
    """Sezonun zengin skor tablosu: güncel sezon -> _load_scores(), skor dosyası
    olan eski sezon (ör. yeni sezon gelince 2025-26) -> _load_scores_for_season(),
    ikisi de yoksa None (çağıran eski boolean historical yoluna düşer).
    Eskiden bu kontrol her uçta `season == "2025-26"` diye sabitti."""
    if season == season_data.current_season():
        return _load_scores()
    return _load_scores_for_season(season)


def _apply_prospect(df: pd.DataFrame, max_age=None) -> pd.DataFrame:
    """P3 prospect alanlarını ekle (floor/ceiling/grade/tier + strengths/weaknesses).
    max_age: bu yaşın üstü prospect NaN (EuroLeague=21). Hata olursa df'i döner."""
    try:
        from prospect import add_prospect_fields
        return add_prospect_fields(df, max_age=max_age)
    except Exception as e:
        print(f"[UYARI] prospect fields: {e}", flush=True)
        return df


def _prospect_dict(row) -> Optional[dict]:
    """Detail endpoint için prospect alt-objesi (yoksa None)."""
    if "prospect_grade" not in row.index or pd.isna(row.get("prospect_grade")):
        return None
    def _num(k):
        return round(float(row[k]), 1) if k in row.index and pd.notna(row.get(k)) else None
    def _lst(k):
        v = row.get(k)
        return list(v) if v is not None and not isinstance(v, float) else []
    # P4: 1983+ NBA giriş-profili komparabılları ("genç X'e benziyor")
    comps = []
    try:
        from comparables import find_comparables, SC as _SC
        vec = [float(row.get(c, 0) or 0) for c in _SC]
        comps = find_comparables(vec, DATA / "historical__labeled.parquet",
                                 k=4, pos=row.get("POS5") or row.get("POSITION"))
    except Exception as e:
        print(f"[UYARI] comparables: {e}", flush=True)

    from prospect import FLOOR_VALIDATED, CEILING_VALIDATED, GRADE_VALIDATED
    return {
        "grade":      _num("prospect_grade"),
        "tier":       row.get("prospect_tier", ""),
        "floor":      _num("prospect_floor"),
        "ceiling":    _num("prospect_ceiling"),
        "strengths":  _lst("strengths"),
        "weaknesses": _lst("weaknesses"),
        "comparables": comps,
        # floor gerçek NBA backtest'ine karşı doğrulandı (Spearman 0.14→0.20);
        # ceiling/grade sabitleri hâlâ varsayılan — bkz. prospect.py modül docstring'i.
        "floor_validated":   FLOOR_VALIDATED,
        "ceiling_validated": CEILING_VALIDATED,
        "grade_validated":   GRADE_VALIDATED,
    }


@app.get("/api/comparables")
def get_comparables(
    name:    str = Query(..., description="Oyuncu adı"),
    league:  str = Query("nba", description="nba | gleague | ncaa | euroleague"),
    season:  str = Query("2025-26"),
    k:       int = Query(5, ge=1, le=20),
):
    """Bağımsız comparables sorgusu — herhangi bir ligden herhangi bir oyuncu için
    1983+ NBA giriş-profili (rookie sezon) benzerleri. Önceden yalnızca G-League/NCAA/
    EuroLeague'in /scores yanıtına gömülüydü (prospect gate'ine bağlıydı, NBA'de hiç
    yoktu) — bu artık yaş/prospect kısıtından bağımsız, tek başına sorgulanabilir."""
    loaders = {
        "nba":        lambda: _load_scores(),
        "gleague":    lambda: _load_gleague_scores(season),
        "ncaa":       lambda: _load_ncaa_scores(season),
        "euroleague": lambda: _load_euroleague_scores(season),
    }
    if league not in loaders:
        raise HTTPException(400, f"Unknown league '{league}'. Use nba|gleague|ncaa|euroleague")
    try:
        df = loaders[league]()
    except FileNotFoundError:
        raise HTTPException(503, f"{league} data not available")

    match = _match_player(df, name)
    if match.empty:
        raise HTTPException(404, f"{name} not found in {league}")
    row = match.iloc[0]

    from comparables import find_comparables, SC as _SC
    vec = [float(row.get(c, 0) or 0) for c in _SC]
    comps = find_comparables(vec, DATA / "historical__labeled.parquet",
                             k=k, pos=row.get("POS5") or row.get("POSITION"))
    return {
        "name":         row["PLAYER_NAME"],
        "league":       league,
        "primary_arch": row.get("primary_arch", ""),
        "comparables":  comps,
    }


def _league_seasons(league: str) -> list[str]:
    """Diskte cache'lenmiş {league}__{season}__player_scores.parquet dosyalarından
    mevcut sezon listesini çıkarır (en yeni önce)."""
    prefix = f"{league}__"
    suffix = "__player_scores.parquet"
    out = []
    for p in DATA.glob(f"{prefix}*{suffix}"):
        season = p.name[len(prefix):-len(suffix)]
        out.append(season)
    return sorted(out, reverse=True)


@lru_cache(maxsize=8)
def _load_gleague_scores(season: str = "2025-26") -> pd.DataFrame:
    """G-League player scores — gleague__{season}__player_scores.parquet."""
    p = DATA / f"gleague__{season}__player_scores.parquet"
    if not p.exists():
        raise FileNotFoundError(f"G-League {season} data not found. Run: python src/fetch_gleague.py --season {season}")
    df = pd.read_parquet(p)
    score_cols = [c for c in df.columns if c.startswith("score_")]
    df[score_cols] = df[score_cols].fillna(0)
    df["POS5"] = _assign_pos5(df)
    if "overall_score" in df.columns:
        df["overall_pct"] = df["overall_score"].rank(pct=True, na_option="keep").round(3)
        def _tier(pct):
            if pd.isna(pct): return ""
            if pct >= 0.90: return "Elite"
            if pct >= 0.75: return "Star"
            if pct >= 0.50: return "Starter"
            return "Role Player"
        df["overall_tier"] = df["overall_pct"].apply(_tier)
    df = _apply_prospect(df)   # P3: floor/ceiling/grade/tier + güçlü/zayıf
    return df


@lru_cache(maxsize=8)
def _load_euroleague_scores(season: str = "2025-26") -> pd.DataFrame:
    """EuroLeague player scores — euroleague__{season}__player_scores.parquet."""
    p = DATA / f"euroleague__{season}__player_scores.parquet"
    if not p.exists():
        raise FileNotFoundError(f"EuroLeague {season} data not found. Run: python src/fetch_euroleague.py --season {season}")
    df = pd.read_parquet(p)
    score_cols = [c for c in df.columns if c.startswith("score_")]
    df[score_cols] = df[score_cols].fillna(0)
    df["POS5"] = _assign_pos5(df)
    if "overall_score" in df.columns:
        df["overall_pct"] = df["overall_score"].rank(pct=True, na_option="keep").round(3)
        def _tier(pct):
            if pd.isna(pct): return ""
            if pct >= 0.90: return "Elite"
            if pct >= 0.75: return "Star"
            if pct >= 0.50: return "Starter"
            return "Role Player"
        df["overall_tier"] = df["overall_pct"].apply(_tier)
    # EuroLeague: draft-and-stash gençleri — age>20 (yani 21+) prospect notu almaz.
    # AGE feed'de hiç yoksa (age.isna() tümü True) prospect.py fail-closed davranır:
    # HERKES prospect notundan düşer, sessizce. Bunu görünür kılmak için uyar.
    if "AGE" in df.columns and df["AGE"].notna().sum() == 0 and len(df) > 0:
        print(f"[UYARI] EuroLeague AGE kolonu tamamen boş — prospect notu HİÇBİR oyuncuya "
              f"verilmeyecek (fail-closed). euroleague-api feed'inde player.age eksik olabilir.",
              flush=True)
    df = _apply_prospect(df, max_age=20)
    return df


@lru_cache(maxsize=8)
def _load_ncaa_scores(season: str = "2025-26") -> pd.DataFrame:
    """NCAA D-I player scores — ncaa__{season}__player_scores.parquet."""
    p = DATA / f"ncaa__{season}__player_scores.parquet"
    if not p.exists():
        raise FileNotFoundError(f"NCAA {season} data not found. Run: python src/fetch_ncaa.py --season {season}")
    df = pd.read_parquet(p)
    score_cols = [c for c in df.columns if c.startswith("score_")]
    df[score_cols] = df[score_cols].fillna(0)
    df["POS5"] = _assign_pos5(df)
    if "overall_score" in df.columns:
        df["overall_pct"] = df["overall_score"].rank(pct=True, na_option="keep").round(3)
        def _tier(pct):
            if pd.isna(pct): return ""
            if pct >= 0.90: return "Elite"
            if pct >= 0.75: return "Star"
            if pct >= 0.50: return "Starter"
            return "Role Player"
        df["overall_tier"] = df["overall_pct"].apply(_tier)
    df = _apply_prospect(df)   # P3: floor/ceiling/grade/tier + güçlü/zayıf
    return df


def _scores_key() -> tuple:
    """Güncel skor tablosunun kimliği: (sezon, dosya mtime). Skorlardan türeyen
    önbellekler bununla anahtarlanır — sunucudaki sezon işi skorları her gün
    yeniden üretiyor, sezon da değişebiliyor (api/nba_season_sync.py)."""
    season = season_data.current_season()
    p = season_data.season_file(season, "player_scores")
    return (season, p.stat().st_mtime if p.exists() else 0.0)


def _load_duo_compat() -> pd.DataFrame:
    return _load_duo_compat_for(_scores_key())


@lru_cache(maxsize=2)
def _load_duo_compat_for(key: tuple) -> pd.DataFrame:
    # Takım içi duo'lar güncel sezonun kadrolarından. Hazır parquet (export_excel.py
    # çıktısı) o sezon için varsa okunur; yoksa güncel skorlardan hesaplanır
    # (~30 sn, ilk seferde). Diske yazılmaz: skorlar her gün yenileniyor.
    season = key[0]
    p = season_data.season_file(season, "duo_compat")
    if p.exists():
        return pd.read_parquet(p)
    scores = _load_scores()
    from score_compat import duo_compatibility, season_min_games
    return duo_compatibility(scores, affinity_matrix=_affinity_or_none(), min_games=season_min_games(scores, 20))


def _load_lineup_compat() -> pd.DataFrame:
    return _load_lineup_compat_for(_scores_key())


@lru_cache(maxsize=2)
def _load_lineup_compat_for(key: tuple) -> pd.DataFrame:
    scores = _load_scores()
    from score_compat import top_lineup_combos, season_min_games
    # Sezon başında kimse 35 maça ulaşmamış olur (2026-27 Aralık: liste boştu)
    return top_lineup_combos(scores, top_n=3000, min_gp=season_min_games(scores, 35), min_mpg=22.0, pool_size=40,
                             affinity_matrix=_affinity_or_none())


def _load_lineup_compat_positional() -> pd.DataFrame:
    return _load_lineup_compat_positional_for(_scores_key())


@lru_cache(maxsize=2)
def _load_lineup_compat_positional_for(key: tuple) -> pd.DataFrame:
    scores = _load_scores()
    from score_compat import top_lineup_combos_positional, season_min_games
    # top_n=50: greedy inline tüm 248K üzerinde çalışıyor, 50 unique lineup döner
    return top_lineup_combos_positional(scores, top_n=50, min_gp=season_min_games(scores, 35), min_mpg=22.0, pool_per_pos=12,
                                        affinity_matrix=_affinity_or_none())


# Sezon anahtarlı (yeni sezon gelince eski kadrolarla hesaplanmış sonuç kalmasın);
# bakım modu vb. eski çağıranlar cache_clear() kullanıyor.
_load_duo_compat.cache_clear = _load_duo_compat_for.cache_clear
_load_lineup_compat.cache_clear = _load_lineup_compat_for.cache_clear
_load_lineup_compat_positional.cache_clear = _load_lineup_compat_positional_for.cache_clear


@lru_cache(maxsize=1)
def _load_affinity() -> pd.DataFrame:
    """Gerçek NBA lineup NET_RATING/win% verisinden hesaplanmış ampirik arketip-
    arketip uyum matrisi (bkz. src/affinity.py + run_affinity.py).
    ÖNEMLİ — SADECE 2025-26 NBA sezonu için geçerli: bu, o sezonun gerçek
    lineup verisinden türetildi (season_data.LINEUP_SEASON; güncel NBA sezonu
    değişse de dosya o sezondan okunur, yeni lineup verisi üretilene kadar
    arketip-çifti harmanı güncel NBA skorlarına da uygulanır). _load_scores() (= güncel NBA) üzerinde
    çalışan lineup/duo fonksiyonlarına (duo_compatibility, top_lineup_combos,
    top_lineup_combos_positional, lineup_score_from_names) affinity_matrix=
    olarak geçirilebilir. Tarihsel sezonlar / G-League / NCAA / EuroLeague için
    böyle bir dosya yok — o yollar her zaman roles.AFFINITY_MATRIX (elle
    yazılmış öncül) varsayılanına düşer; bu fonksiyonun sonucu kör kopyalanıp
    başka bir sezon/lig skorlamasına geçirilmemeli."""
    p = season_data.season_file(season_data.LINEUP_SEASON, "affinity_matrix")
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def _blended_affinity_matrix() -> tuple[pd.DataFrame, dict]:
    """PRIOR (roles.AFFINITY_MATRIX, elle yazılmış) + ham empirik'in (_load_affinity())
    adaptif-alpha harmanı — /api/affinity endpoint'iyle TEK KAYNAK.

    2026-07 denetiminde bulundu: /api/affinity (Affinity sayfası + oyun modları,
    fetch("/api/affinity")) bu harman mantığını kendi içinde taşıyordu, ama
    duo_compatibility/top_lineup_combos/lineup_score_from_names'e (Lineups
    sayfası) geçirilen _affinity_or_none() SADECE ham empirik veriyi
    döndürüyordu — az örnekli (Hub/Ecosystem gibi <10 oyunculu) arketip
    çiftlerinde ham empirik çok gürültülü/ekstrem çıkabiliyordu (örn. 0.139),
    PRIOR'a yakın kalan harmanlı sürümden TAMAMEN FARKLI bir sayı — aynı çift
    için Affinity sayfası "orta uyum" derken Lineups sayfası "çok düşük uyum"
    gösterebiliyordu. Artık ikisi de bu fonksiyonu kullanıyor.

    Döner: (blend edilmiş DataFrame, pair->dakika sample_counts dict)."""
    from roles import AFFINITY_MATRIX as PRIOR
    empirical = _load_affinity()
    pair_min: dict = {}
    sample_counts: dict = {}
    try:
        lu = _load_lineups_with_archs()
        if not lu.empty and "_archs" in lu.columns:
            from itertools import combinations as _comb
            for _, row in lu.iterrows():
                archs = [a for a in row["_archs"] if a]
                mins  = float(row.get("MIN", 0) or 0)
                for a, b in _comb(sorted(set(archs)), 2):
                    pair_min[(a, b)] = pair_min.get((a, b), 0) + mins
            for (a, b), total_min in pair_min.items():
                sample_counts.setdefault(a, {})[b] = round(total_min)
                sample_counts.setdefault(b, {})[a] = round(total_min)
    except Exception:
        pass

    if empirical.empty:
        return PRIOR, sample_counts

    df = PRIOR.copy()
    for a in df.index:
        for b in df.columns:
            if a in empirical.index and b in empirical.columns:
                v = empirical.loc[a, b]
                if pd.notna(v):
                    # Adaptif alpha: 2000+ dakika → max 0.6 empirik ağırlık
                    pair_mins = pair_min.get(tuple(sorted([a, b])), 0)
                    alpha = min(0.6, pair_mins / 2000)
                    df.loc[a, b] = round((1 - alpha) * df.loc[a, b] + alpha * float(v), 3)
    return df, sample_counts


def _affinity_or_none() -> pd.DataFrame | None:
    """Harmanlı (PRIOR+empirik) matris — /api/affinity ile AYNI kaynak.
    Boşsa None (affinity_matrix= call-site'larında tek satırlık kullanım için)."""
    df, _ = _blended_affinity_matrix()
    return df if not df.empty else None


_HIST_STAT_COLS = ["STL", "BLK", "FGA", "FG_PCT", "FG3A", "FG3_PCT", "TEAM_ABBREVIATION"]


@lru_cache(maxsize=1)
def _load_position_lookup() -> pd.DataFrame:
    """BBref'ten derlenen pozisyon lookup tablosu. Yoksa boş DataFrame döner."""
    p = DATA / "position_lookup.parquet"
    if not p.exists():
        return pd.DataFrame(columns=["PLAYER_NAME", "SEASON", "POS_PRIMARY", "POS_SECONDARY"])
    return pd.read_parquet(p)

@lru_cache(maxsize=60)
def _load_hist_base_stats(season: str) -> pd.DataFrame:
    """Belirtilen sezon için hist_Base parquet'inden ek stat sütunlarını yükler."""
    p = DATA / f"{season}__hist_Base.parquet"
    if not p.exists():
        return pd.DataFrame()
    try:
        base = pd.read_parquet(p)
        avail = ["PLAYER_ID"] + [c for c in _HIST_STAT_COLS if c in base.columns]
        return base[avail] if len(avail) > 1 else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


@lru_cache(maxsize=1)
def _load_historical() -> pd.DataFrame:
    p = DATA / "historical__labeled.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def _safe(df: pd.DataFrame) -> list[dict]:
    """NaN/Inf'leri temizleyip JSON-serileştirilebilir dict listesi döner.
    Numeric NaN → null (oyuncu GP eşiği altındaysa overall_score null gelir),
    string NaN → "" (frontend'de güvenli).
    """
    df = df.replace([np.inf, -np.inf], np.nan)
    str_cols = df.select_dtypes(include=["object"]).columns
    df = df.copy()
    df[str_cols] = df[str_cols].fillna("")
    return json.loads(df.to_json(orient="records"))


# ─── SEO ──────────────────────────────────────────────────────────────────────

BASE_URL = SITE_URL   # env-driven (Render: onrender default; Railway: SITE_URL set edilir)
# 2026-08: site tek domainde iki bağımsız spora ayrıldı — spor sayfaları artık
# /basketball/* altında (eski öneksiz URL'ler frontend'de kalıcı yönlendiriliyor,
# bkz. App.jsx Legacy). /football henüz geliştirme aşamasında ve noindex, o yüzden
# sitemap'e girmiyor; yayına hazır olunca buraya eklenmeli.
STATIC_ROUTES = [
    "/", "/blog",
    "/basketball/game", "/basketball/players", "/basketball/explore", "/basketball/compare",
    "/basketball/lineups", "/basketball/affinity", "/basketball/glossary", "/basketball/about",
    "/basketball/gleague", "/basketball/ncaa", "/basketball/euroleague",
]

@app.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots_txt():
    return f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n"

@app.get("/sitemap.xml", response_class=PlainTextResponse, include_in_schema=False)
def sitemap_xml():
    import urllib.parse
    static_urls = "\n".join(
        f"  <url><loc>{BASE_URL}{r}</loc><changefreq>weekly</changefreq><priority>{'1.0' if r == '/' else '0.8'}</priority></url>"
        for r in STATIC_ROUTES
    )
    player_urls = ""
    try:
        sp = season_data.season_file(season_data.current_season(), "player_scores")
        if sp.exists():
            names = pd.read_parquet(sp, columns=["PLAYER_NAME"])["PLAYER_NAME"].dropna()
            player_urls = "\n".join(
                f'  <url><loc>{BASE_URL}/basketball/players/{urllib.parse.quote(str(n), safe="")}</loc>'
                f'<changefreq>weekly</changefreq><priority>0.6</priority></url>'
                for n in names
            )
    except Exception:
        pass
    # 2026-08 (roadmap §4.2/§5): yayınlanmış blog yazıları sitemap'te hiç
    # yoktu — SEO içerik hub'ı (Blog.jsx/BlogPost.jsx, zaten canlı) yazılar
    # yazıldıkça Google'a hiç ulaşmazdı. published olanlar (App.jsx'teki
    # /blog/:slug rotasıyla birebir) burada da listeleniyor.
    blog_urls = ""
    try:
        with get_conn() as conn:
            slugs = conn.execute(
                "SELECT slug, updated_at FROM articles WHERE status='published' ORDER BY created_at DESC"
            ).fetchall()
        blog_urls = "\n".join(
            f'  <url><loc>{BASE_URL}/blog/{urllib.parse.quote(str(r["slug"]), safe="")}</loc>'
            f'<changefreq>monthly</changefreq><priority>0.7</priority></url>'
            for r in slugs
        )
    except Exception:
        pass
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{static_urls}
{player_urls}
{blog_urls}
</urlset>"""
    from fastapi.responses import Response
    return Response(content=xml, media_type="application/xml")

# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/meta")
def get_meta():
    """Veri güncelliği + sezon + oyuncu sayısı."""
    import datetime
    _auto_invalidate()
    df = _load_scores()
    season = season_data.current_season()
    scores_path = season_data.season_file(season, "player_scores")
    last_updated = None
    if scores_path.exists():
        mtime = scores_path.stat().st_mtime
        last_updated = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
    ranked = df[df["overall_score"].notna()] if "overall_score" in df.columns else df
    on, retry = _maintenance()
    return {
        "season":       season,
        "player_count": int(len(ranked)),
        "last_updated": last_updated,
        "maintenance":  on,
        "retry_after":  retry if on else None,
    }


@app.get("/api/player-names")
def get_player_names():
    """Tüm oyuncu adları — frontend autocomplete için."""
    _auto_invalidate()
    df = _load_scores()
    return {"names": sorted(df["PLAYER_NAME"].dropna().tolist())}


from .auth import require_admin as _require_admin_early

@app.post("/api/admin/clear-cache")
def clear_cache(_user=Depends(_require_admin_early)):
    """lru_cache'i temizle — yeni formülle lineup'lar yeniden hesaplanır."""
    _load_scores.cache_clear()
    _load_gleague_scores.cache_clear()
    _load_euroleague_scores.cache_clear()
    _load_ncaa_scores.cache_clear()
    _load_duo_compat.cache_clear()
    _load_lineup_compat.cache_clear()
    _load_lineup_compat_positional.cache_clear()
    _load_affinity.cache_clear()
    _load_historical.cache_clear()
    _load_hist_base_stats.cache_clear()
    _load_real_lineups.cache_clear()
    _load_lineups_with_archs.cache_clear()
    _load_position_lookup.cache_clear()
    _load_role_stats.cache_clear()
    # Oda draftının çark havuzu da önbellekli — yeni sezon çekildikten sonra
    # temizlenmezse odalar eski kulüp listesiyle dönmeye devam eder.
    try:
        from .football_ws import _pairs_cached
        _pairs_cached.cache_clear()
    except Exception:
        pass
    global _SCORES_MTIME, _HIST_MTIME
    _SCORES_MTIME = 0.0
    _HIST_MTIME   = 0.0
    with _CACHE_LOCK:
        _RESP_CACHE.clear()
    return {"status": "cleared", "message": "Tüm cache temizlendi. Sonraki istek verileri yeniden hesaplar."}


def _backfill_roster_json_once() -> dict:
    """Faz 4 (Board Challenge) öncesi kaydedilmiş salarycap skorları roster_json
    taşımıyordu (o kolon sonradan eklendi) — bu yüzden Board her zaman boş
    görünüyordu, mevcut kullanıcıların leaderboard'u olsa bile. lineup_json'daki
    isimlerden (aksan/case-duyarsız TAM eşleşme, _match_player'ın kullandığı
    _fold ile) _load_scores() üzerinden tam oyuncu satırı kurup roster_json'a
    yazar. Eşleşmeyen/çoklu-eşleşen isim varsa o satır atlanır (roster_json NULL
    kalır — board'da hiç görünmez, mevcut güvenli varsayılan, yanlış oyuncu
    gösterme riski yok). _cost/_posPenalty eski kayıtlarda bilinmiyor, güvenli
    varsayılana (0 / 1.0) düşer — sadece görsel, çekirdek arketip/skor eşleşmesi
    doğru olduğu sürece draft/simülasyon mantığını etkilemez. İdempotent:
    yalnızca roster_json IS NULL olan satırlara dokunur — deploy'da HER
    başlangıçta otomatik çağrılır (bkz. dosya sonundaki startup bloğu), elle
    admin isteği atmaya gerek yok."""
    df = _load_scores()
    score_cols = [c for c in df.columns if c.startswith("score_")]
    keep = [c for c in ["PLAYER_NAME", "primary_arch", "overall_score"] + score_cols if c in df.columns]
    sub = df[keep].copy()
    sub["_fold"] = sub["PLAYER_NAME"].map(_fold)
    dupe_folds = set(sub["_fold"][sub["_fold"].duplicated()])

    lookup = {}
    for _, row in sub.iterrows():
        f = row["_fold"]
        if f in dupe_folds:
            continue  # aynı ada katlanan birden fazla oyuncu — belirsiz, atla
        d = {k: row[k] for k in keep}
        for k, v in d.items():
            if isinstance(v, float) and v != v:  # NaN
                d[k] = None
        lookup[f] = d

    updated, skipped = 0, 0
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, lineup_json FROM lineup_games WHERE mode = 'salarycap' AND roster_json IS NULL"
        ).fetchall()
        for r in rows:
            try:
                names = json.loads(r["lineup_json"] or "[]")
            except Exception:
                skipped += 1
                continue
            if not isinstance(names, list) or len(names) != 9:
                skipped += 1
                continue
            roster = []
            ok = True
            for n in names:
                p = lookup.get(_fold(n))
                if not p:
                    ok = False
                    break
                roster.append({**p, "_season": "2025-26", "_cost": 0, "_posPenalty": 1.0})
            if not ok:
                skipped += 1
                continue
            conn.execute("UPDATE lineup_games SET roster_json = ? WHERE id = ?",
                        (json.dumps(roster), r["id"]))
            updated += 1
    return {"updated": updated, "skipped": skipped, "total_candidates": len(rows)}


@app.post("/api/admin/backfill-roster-json")
def backfill_roster_json(_user=Depends(_require_admin_early)):
    """Elle tetikleme yolu — normalde gerekmez (her deploy'da otomatik çalışır,
    bkz. _backfill_roster_json_once), sadece yeni bir isim-eşleştirme kuralı
    denemek için elle tekrar tetiklemek gerekirse burada duruyor."""
    return _backfill_roster_json_once()

def _auto_invalidate():
    """Parquet dosyaları değiştiyse lru_cache'i otomatik temizle."""
    global _HIST_MTIME
    # Güncel sezonun skorları artık (sezon, yol, mtime) anahtarıyla önbellekte
    # (_load_scores): dosya ya da sezon değişince kendiliğinden yeniden okunur.
    hp = DATA / "historical__labeled.parquet"
    if hp.exists():
        mt = hp.stat().st_mtime
        if mt != _HIST_MTIME:
            _load_historical.cache_clear()
            _HIST_MTIME = mt


@app.get("/api/components")
def get_components():
    """Tüm bileşen adları + core/modifier ayrımı."""
    return {
        "all":  COMP_COLS,
        "core": CORE,
        "modifiers": [c for c in COMP_COLS if c not in CORE],
    }


def _arch_counts(df: pd.DataFrame) -> dict:
    """Arketip filtresi HARİÇ diğer filtreler uygulanmış tablodan primary_arch
    sayıları — Players filtre kolonundaki "arketip · sayı" listesi (handoff 3b).
    Sayı, o arketip seçilince gelecek sonuç sayısıyla birebir aynı olsun diye
    arketip filtresinden ÖNCE sayılır."""
    if "primary_arch" not in df.columns:
        return {}
    vc = df["primary_arch"].dropna().astype(str)
    vc = vc[vc.str.len() > 0].value_counts()
    return {k: int(v) for k, v in vc.items()}


@app.get("/api/players")
def get_players(
    search:    Optional[str] = Query(None, description="İsim arama"),
    team:      Optional[str] = Query(None),
    position:  Optional[str] = Query(None),
    arch:      Optional[str] = Query(None, description="Core noun filtre (primary_arch)"),
    modifier:  Optional[str] = Query(None, description="Modifier tag filtre (score >= threshold)"),
    tier:      Optional[str] = Query(None, description="Tier filtre (Elite | Star | Starter | Role Player)"),
    min_score: float = Query(0.0, ge=0, le=1),
    min_gp:    Optional[int] = Query(None, ge=0, description="Minimum oynanan maç"),
    sort_by:   str = Query("overall_score", description="Sıralama: overall_score | PTS | REB | AST"),
    limit:     int = Query(50, ge=1, le=500),
    offset:    int = Query(0, ge=0),
):
    """Oyuncu listesi — filtre + sayfalama."""
    _auto_invalidate()
    df = _load_scores().copy()

    if search:
        df = _search_player(df, search)
    if team:
        df = df[df["TEAM_ABBREVIATION"].str.upper() == team.upper()]
    if position:
        pos_upper = position.upper()
        if pos_upper in ("PG", "SG", "SF", "PF", "C") and "POS5" in df.columns:
            df = df[df["POS5"] == pos_upper]
        elif "POSITION" in df.columns:
            df = df[df["POSITION"].str.contains(position, case=False, na=False)]
    if modifier:
        col = f"score_{modifier}"
        if col in df.columns:
            from signatures import COMPONENT_SIGNATURES as _CS
            thr = _CS.get(modifier, {}).get("percentile_threshold", 0.75)
            df = df[df[col] >= thr]
    if tier and "overall_tier" in df.columns:
        df = df[df["overall_tier"].str.lower() == tier.lower()]
    if min_score > 0 and "overall_score" in df.columns:
        df = df[df["overall_score"] >= min_score]
    if min_gp is not None and "GP" in df.columns:
        df = df[df["GP"] >= min_gp]

    # Arketip sayıları arketip filtresinden önce (bkz. _arch_counts)
    arch_counts, arch_total = _arch_counts(df), len(df)
    if arch:
        df = df[df["primary_arch"].str.lower() == arch.lower()]

    valid_sort = sort_by if sort_by in df.columns else "overall_score"
    df = df.sort_values(valid_sort, ascending=False, na_position="last")

    total = len(df)
    page  = df.iloc[offset: offset + limit]

    return {
        "total":   total,
        "offset":  offset,
        "limit":   limit,
        "pool":    len(_load_scores()),
        "arch_counts": arch_counts,
        "arch_total": arch_total,
        "players": _safe(page),
    }


@app.get("/api/players/{player_name}/scores")
def get_player_scores(player_name: str):
    """Tek oyuncunun bileşen skor profili."""
    df = _load_scores()
    match = _match_player(df, player_name)
    if match.empty:
        raise HTTPException(status_code=404, detail=f"{player_name} not found")

    row = match.iloc[0]
    score_cols = [c for c in df.columns if c.startswith("score_")]
    scores = {c.replace("score_",""):round(float(row[c]),3) for c in score_cols}

    score_cols_core = [c for c in score_cols if c.replace("score_","") in CORE_NOUNS]
    score_cols_mod  = [c for c in score_cols if c.replace("score_","") in MODIFIER_TAGS]
    core_scores = {c.replace("score_",""):round(float(row[c]),3) for c in score_cols_core}
    mod_scores  = {c.replace("score_",""):round(float(row[c]),3) for c in score_cols_mod}

    # Aktif modifier taglar (eşik geçilmiş olanlar)
    from signatures import COMPONENT_SIGNATURES as CS
    active_modifiers = [
        m for m, sc in mod_scores.items()
        if sc >= CS.get(m, {}).get("percentile_threshold", 0.75)
    ]

    # Rol vektörü
    role_vec = compute_role_vec(dict(row))
    role_scores = {slot: round(float(role_vec[i]), 3) for i, slot in enumerate(ROLE_SLOTS)}

    return {
        "name":          row["PLAYER_NAME"],
        "team":          row.get("TEAM_ABBREVIATION",""),
        "position":      row.get("POSITION",""),
        "pos5":          row.get("POS5",""),
        "pos5_secondary":row.get("POS5_SECONDARY",""),
        "pos5_tertiary": row.get("POS5_TERTIARY",""),
        "gp":            int(row.get("GP",0)) if pd.notna(row.get("GP",0)) else 0,
        "pts":           round(float(row["PTS"]),1) if "PTS" in row.index and pd.notna(row.get("PTS")) else None,
        "reb":           round(float(row["REB"]),1) if "REB" in row.index and pd.notna(row.get("REB")) else None,
        "ast":           round(float(row["AST"]),1) if "AST" in row.index and pd.notna(row.get("AST")) else None,
        "primary_arch":  row.get("primary_arch",""),
        "overall_score": round(float(row["overall_score"]),3) if pd.notna(row.get("overall_score")) else None,
        "overall_pct":   round(float(row["overall_pct"]),3) if pd.notna(row.get("overall_pct")) else None,
        "overall_tier":  row.get("overall_tier",""),
        "bpm":           round(float(row["BPM"]),1)  if "BPM"  in row.index and pd.notna(row.get("BPM"))  else None,
        "obpm":          round(float(row["OBPM"]),1) if "OBPM" in row.index and pd.notna(row.get("OBPM")) else None,
        "dbpm":          round(float(row["DBPM"]),1) if "DBPM" in row.index and pd.notna(row.get("DBPM")) else None,
        "scores":        core_scores,
        "modifier_scores": mod_scores,
        "active_modifiers": active_modifiers,
        "role_scores":   role_scores,
        "confidence_margin": _confidence_margin(int(row.get("GP", 70)) if pd.notna(row.get("GP")) else 70),
        # UI v3 (B7/B13/B14): sıra, yaş, beşli sayısı, açıklama girdileri, son üç sezon — hepsi eklemeli alanlar
        **_player_profile_extras(df, row),
    }


@lru_cache(maxsize=1)
def _lineups_raw() -> pd.DataFrame:
    p = season_data.season_file(season_data.LINEUP_SEASON, "lineups_5man")
    return pd.read_parquet(p, columns=["GROUP_ID", "MIN"]) if p.exists() else pd.DataFrame(columns=["GROUP_ID", "MIN"])


def _player_history(pid, name: str) -> pd.DataFrame:
    """Tarihsel tabloda oyuncunun satırları: önce PLAYER_ID, yoksa isim."""
    hist = _load_historical()
    if hist.empty:
        return hist
    if pid is not None and pd.notna(pid) and "PLAYER_ID" in hist.columns:
        hit = hist[hist["PLAYER_ID"] == pid]
        if not hit.empty:
            return hit
    return _match_player(hist, name)


def _scored_season_rows(name: str, hist_match: pd.DataFrame | None, limit: int = 3) -> dict:
    """Güncel sezon dışında skor dosyası olan ama tarihsel tabloda OLMAYAN
    sezonlardaki satırlar (yeni sezon gelince 2025-26 gibi). Tarihsel tabloda
    olan sezonlar oradan gelmeye devam eder: iki uç aynı satırları vermeli
    (/api/player/career ve /api/players/{name}/scores)."""
    in_hist = set(hist_match["SEASON"]) if hist_match is not None and not hist_match.empty else set()
    current = season_data.current_season()
    out: dict = {}
    for s in season_data.scored_seasons():
        if s == current or s in in_hist:
            continue
        prev = _season_scores(s)
        m = _match_player(prev, name) if prev is not None else None
        if m is not None and not m.empty:
            out[s] = m.iloc[0]
        if len(out) >= limit:
            break
    return out


def _player_profile_extras(df: pd.DataFrame, row: pd.Series) -> dict:
    from . import player_profile as pp
    name_match = _player_history(row.get("PLAYER_ID"), str(row["PLAYER_NAME"]))
    return pp.profile_extras(df, row, _lineups_raw(), _load_historical(), name_match,
                             scored=_scored_season_rows(str(row["PLAYER_NAME"]), name_match))


@app.get("/api/players/{player_name}/duo-partners")
def get_duo_partners(player_name: str, limit: int = Query(20, ge=1, le=100)):
    """Bir oyuncunun en uyumlu duo ortakları."""
    df = _load_duo_compat()
    p = player_name.lower()
    mask = (df["Oyuncu_1"].str.lower().str.contains(p, na=False) |
            df["Oyuncu_2"].str.lower().str.contains(p, na=False))
    result = df[mask].head(limit)

    # Partner adını öne al
    rows = []
    for _, r in result.iterrows():
        if p in r["Oyuncu_1"].lower():
            partner, partner_team, partner_arch = r["Oyuncu_2"], r["Takım_2"], r["Arketip_2"]
            self_arch = r["Arketip_1"]
        else:
            partner, partner_team, partner_arch = r["Oyuncu_1"], r["Takım_1"], r["Arketip_1"]
            self_arch = r["Arketip_2"]
        rows.append({
            "partner":      partner,
            "partner_team": partner_team,
            "partner_arch": partner_arch,
            "self_arch":    self_arch,
            "coverage":     r["Kapsama"],
            "complement":   r["Tamamlama"],
            "affinity":     r["Affinity"],
            "duo_score":    r["Uyum_Skoru"],
            "n_strong":     r["Guclu_Bilesен"],
        })
    return rows


@app.get("/api/duo-compat")
def get_duo_compat(
    arch1: Optional[str] = None,
    arch2: Optional[str] = None,
    same_team: bool = False,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Duo uyum tablosu — arketip filtresiyle."""
    df = _load_duo_compat()

    if arch1:
        df = df[df["Arketip_1"].str.lower() == arch1.lower() |
                df["Arketip_2"].str.lower() == arch1.lower()]
    if same_team:
        df = df[df["Takım_1"] == df["Takım_2"]]

    total = len(df)
    return {
        "total":  total,
        "duos":   _safe(df.iloc[offset: offset + limit]),
    }


@app.get("/api/lineup-compat")
def get_lineup_compat(
    limit:      int = Query(50, ge=1, le=500),
    offset:     int = Query(0, ge=0),
    positional: int = Query(1, ge=0, le=1),
    unique:     int = Query(1, ge=0, le=1,
                            description="1=Her oyuncu tek lineup'ta (greedy), 0=tüm liste"),
):
    """
    En uyumlu teorik 5'li kombinasyonlar.
    positional=1 (varsayılan): her pozisyondan tam 1 oyuncu (PG/SG/SF/PF/C).
    positional=0: kısıtsız, en iyi 40 oyuncudan herhangi 5'li.
    unique=1: greedy seçim — her oyuncu yalnızca bir lineup'ta görünür.
    """
    df = _load_lineup_compat_positional() if positional else _load_lineup_compat()
    # Greedy positional'da inline yapılıyor; kısıtsız mod için dışarıdan uygula
    if unique and not positional and not df.empty:
        from score_compat import greedy_unique_lineups
        df = greedy_unique_lineups(df, top_n=limit + offset + 5)
    total = len(df)
    return {
        "total":   total,
        "lineups": _safe(df.iloc[offset: offset + limit]),
    }


@lru_cache(maxsize=1)
def _load_real_lineups() -> pd.DataFrame:
    """Gerçek oynanmış 5'li lineup'ları fit_score ile zenginleştirir."""
    p5 = season_data.season_file(season_data.LINEUP_SEASON, "lineups_5man")
    if not p5.exists():
        return pd.DataFrame()
    lineups = pd.read_parquet(p5)
    lineups = lineups[lineups["MIN"] >= 50].copy().reset_index(drop=True)

    # Lineup'lar LINEUP_SEASON'da oynandı: arketipler de o sezonun skorlarından.
    scores = _season_scores(season_data.LINEUP_SEASON)
    if scores is None:
        scores = _load_scores()
    # İsim lookup: kısaltılmış (A. Edwards) → tam isim
    from collections import defaultdict
    init_last: dict = {}
    last_uniq: dict = {}
    last_count: dict = defaultdict(list)
    for name in scores["PLAYER_NAME"]:
        parts = name.split()
        if not parts:
            continue
        last = parts[-1].lower()
        first_init = parts[0][0].lower() if parts[0] else ""
        init_last[f"{first_init}_{last}"] = name
        last_count[last].append(name)
    for last, names in last_count.items():
        if len(names) == 1:
            last_uniq[last] = names[0]

    def expand(abbr: str) -> str:
        parts = abbr.strip().split()
        if not parts:
            return abbr
        last = parts[-1].lower()
        first_init = parts[0].rstrip(".").lower() if len(parts) > 1 else ""
        k = f"{first_init}_{last}"
        if k in init_last:
            return init_last[k]
        if last in last_uniq:
            return last_uniq[last]
        return abbr

    from score_compat import lineup_score_from_names
    aff = _affinity_or_none()
    fit_scores = []
    for _, row in lineups.iterrows():
        raw = [n.strip() for n in row["GROUP_NAME"].split(" - ")]
        names = [expand(n) for n in raw]
        try:
            res = lineup_score_from_names(names, scores, affinity_matrix=aff)
            fit_scores.append(res.get("lineup_score") or res.get("total_fit"))
        except Exception:
            fit_scores.append(None)
    lineups["fit_score"] = fit_scores
    return lineups


@app.get("/api/lineups/correlation")
def lineups_correlation():
    """Fit skoru ↔ NET_RATING Pearson r (yeni 5-pillar formülü)."""
    df = _load_real_lineups()
    if df.empty or "fit_score" not in df.columns or "NET_RATING" not in df.columns:
        return {"r": None, "n": 0, "p": None}
    sub = df[["fit_score", "NET_RATING"]].dropna()
    if len(sub) < 5:
        return {"r": None, "n": len(sub), "p": None}
    from scipy.stats import pearsonr
    r_val, p_val = pearsonr(sub["fit_score"], sub["NET_RATING"])
    return {"r": round(float(r_val), 3), "n": int(len(sub)), "p": round(float(p_val), 4)}


@app.get("/api/real-lineups")
def get_real_lineups(
    limit:  int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    sort_by: str = Query("NET_RATING", description="NET_RATING veya fit_score"),
    min_min: int = Query(50, ge=0, description="Minimum dakika eşiği"),
    playoff: int = Query(0, ge=0, le=1, description="1=playoff, 0=regular"),
):
    """
    Gerçek oynanmış 5'li lineup'lar — NET_RATING + arketip fit_score.
    r(fit, NET_RATING) ≈ 0.53 (Pearson, n≈79 @MIN>=100).
    """
    # Playoff seçimi
    p5 = season_data.season_file(season_data.LINEUP_SEASON,
                                 "playoff_lineups_5man" if playoff else "lineups_5man")
    if not p5.exists():
        return {"total": 0, "lineups": []}

    df = _load_lineups_with_archs() if not playoff else pd.read_parquet(p5)
    if df.empty:
        return {"total": 0, "lineups": []}

    df = df[df["MIN"] >= min_min].copy()
    sort_col = sort_by if sort_by in df.columns else "NET_RATING"
    df = df.sort_values(sort_col, ascending=False).reset_index(drop=True)

    keep = ["GROUP_NAME", "NET_RATING", "MIN", "PLUS_MINUS", "W_PCT"]
    if "fit_score" in df.columns:
        keep.append("fit_score")
    keep = [c for c in keep if c in df.columns]
    out = df[keep].copy()
    # Tam isim + kişi başı arketip (Affinity drill panel'deki aynı zenginleştirme) —
    # Real Lineups kartlarında arketip-renkli chip'ler için.
    if "_names" in df.columns:
        out["Players"] = df["_names"]
    if "_archs" in df.columns:
        out["Archetypes"] = df["_archs"]
    out = out.iloc[offset: offset + limit]
    return {"total": len(df), "lineups": _safe(out)}


@app.post("/api/lineup-compat/custom")
def custom_lineup_compat(body: dict):
    """
    Verilen 5 oyuncu için uyum skoru hesapla.
    Body: {"players": ["Player A", "Player B", ...]}
    """
    names = body.get("players", [])
    if len(names) < 2:
        raise HTTPException(400, "En az 2 oyuncu gerekli")
    from score_compat import lineup_score_from_names
    scores = _load_scores()
    result = lineup_score_from_names(names, scores, affinity_matrix=_affinity_or_none())
    if not result:
        raise HTTPException(404, "Players not found — check the name list")

    # Per-player skor verileri (era-adjusted frontend scoring için)
    SCORE_KEYS = ["Engine","Ecosystem","Hub","Creator","Connector","Initiator",
                  "Anchor","Force","Spacer","Finisher","Stopper","Rim Runner",
                  "3-and-D","Stretch","Gravity","Slashing","Three-Level"]
    players_data = []
    for name in names:
        nm = name.strip()
        row = _match_player(scores, nm)
        if not row.empty:
            r = row.iloc[0]
            pd_entry = {
                "name": str(r.get("PLAYER_NAME", nm)),
                "primary_arch": str(r.get("primary_arch", "")),
                "overall_score": float(r.get("overall_score", 0) or 0),
                "_season": season_data.current_season(),
            }
            for k in SCORE_KEYS:
                col = f"score_{k}"
                pd_entry[f"score_{k}"] = float(r[col]) if col in r and pd.notna(r[col]) else 0.0
            players_data.append(pd_entry)
    if players_data:
        result["players_data"] = players_data

    # 3-season weighted overall_score context (son 3 sezon, son sezon 2x ağırlıklı)
    hist = _load_historical()
    if not hist.empty and "overall_score" in hist.columns and "SEASON" in hist.columns:
        player_career_scores = {}
        for name in names:
            nm = name.strip()
            rows = _match_player(hist, nm)
            if not rows.empty:
                last3 = rows.sort_values("SEASON").tail(3)
                valid = last3["overall_score"].dropna()
                if len(valid) > 0:
                    # Son sezon 2x, öncekiler 1x
                    wts = [1.0] * len(valid)
                    wts[-1] = 2.0
                    wavg = float(np.average(valid.values, weights=wts))
                    player_career_scores[nm] = round(wavg, 3)
        if player_career_scores:
            result["player_career_scores"] = player_career_scores

    # NaN / numpy type temizle
    def _clean(v):
        if isinstance(v, float) and (v != v):  # NaN check
            return None
        if hasattr(v, "item"):                  # numpy scalar → python
            return v.item()
        return v
    return {k: (_clean(v) if not isinstance(v, (dict, list)) else v)
            for k, v in result.items()}


@lru_cache(maxsize=1)
def _load_lineups_with_archs() -> pd.DataFrame:
    """Real lineup'ları arketip bilgisiyle zenginleştirir; /api/affinity/lineups için."""
    lineups = _load_real_lineups()
    if lineups.empty:
        return lineups
    scores = _load_scores()
    arch_map = {}
    if "primary_arch" in scores.columns:
        arch_map = dict(zip(scores["PLAYER_NAME"], scores["primary_arch"].fillna("")))

    from collections import defaultdict
    init_last: dict = {}
    last_uniq: dict = {}
    last_count: dict = defaultdict(list)
    for name in scores["PLAYER_NAME"]:
        parts = name.split()
        if not parts: continue
        last = parts[-1].lower()
        fi = parts[0][0].lower() if parts[0] else ""
        init_last[f"{fi}_{last}"] = name
        last_count[last].append(name)
    for last, names in last_count.items():
        if len(names) == 1:
            last_uniq[last] = names[0]

    def expand(abbr: str) -> str:
        parts = abbr.strip().split()
        if not parts: return abbr
        last = parts[-1].lower()
        fi = parts[0].rstrip(".").lower() if len(parts) > 1 else ""
        k = f"{fi}_{last}"
        if k in init_last: return init_last[k]
        if last in last_uniq: return last_uniq[last]
        return abbr

    archs_list, names_list = [], []
    for _, row in lineups.iterrows():
        raw = [n.strip() for n in row["GROUP_NAME"].split(" - ")]
        expanded = [expand(n) for n in raw]
        archs_list.append([arch_map.get(n, "") for n in expanded])
        names_list.append(expanded)
    lineups = lineups.copy()
    lineups["_archs"] = archs_list
    lineups["_names"] = names_list
    return lineups


@app.get("/api/affinity")
def get_affinity_endpoint():
    """Arketip x arketip uyum matrisi. Prior (12 noun); empirikal varsa adaptif-alpha
    ile harmanlanır. _blended_affinity_matrix() ile TEK KAYNAK — Lineups/Duo
    sayfalarının kullandığı affinity_matrix= parametresi de artık aynı fonksiyondan
    geliyor (2026-07: önceden bu mantık burada tekrarlanıyordu, call-site'lar ham
    empirik kullanıyordu, aynı arketip çifti için sayfalar arası farklı sayı riski
    vardı — bkz. _blended_affinity_matrix() docstring'i)."""
    ck = "affinity_matrix"
    cached = cache_get(ck)
    if cached: return cached
    df, sample_counts = _blended_affinity_matrix()
    source = "blended" if not _load_affinity().empty else "prior"

    result = {
        "archetypes": list(df.index),
        "matrix": json.loads(df.round(3).to_json()),
        "source": source,
        "sample_counts": sample_counts,
    }
    cache_set(ck, result)
    return result


@app.get("/api/affinity/lineups")
def get_affinity_lineups(
    arch_a: str = Query(..., description="İlk arketip"),
    arch_b: str = Query(..., description="İkinci arketip"),
    limit:  int = Query(10, ge=1, le=50),
):
    """Verilen iki arketipi birlikte içeren gerçek 5'li lineup'lar."""
    lu = _load_lineups_with_archs()
    if lu.empty or "_archs" not in lu.columns:
        return {"total": 0, "lineups": [], "avg_net": None}

    mask = lu["_archs"].apply(lambda archs: arch_a in archs and arch_b in archs)
    filtered = lu[mask].copy()
    if filtered.empty:
        return {"total": 0, "lineups": [], "avg_net": None}

    filtered = filtered.sort_values("NET_RATING", ascending=False).reset_index(drop=True)
    avg_net = round(float(filtered["NET_RATING"].mean()), 2) if "NET_RATING" in filtered.columns else None

    keep = ["GROUP_NAME", "NET_RATING", "MIN", "PLUS_MINUS", "fit_score"]
    keep = [c for c in keep if c in filtered.columns]
    out = filtered[keep].copy()
    # Tam isim + kişi başı arketip (zaten _load_lineups_with_archs'ta hesaplı) —
    # drill panel'de "Player · Archetype" satırları için.
    if "_names" in filtered.columns:
        out["Players"] = filtered["_names"]
    if "_archs" in filtered.columns:
        out["Archetypes"] = filtered["_archs"]
    out = out.iloc[:limit]
    return {
        "total":   int(len(filtered)),
        "avg_net": avg_net,
        "lineups": _safe(out),
    }


def _load_role_stats() -> dict:
    return _load_role_stats_for(_scores_key())


@lru_cache(maxsize=2)
def _load_role_stats_for(key: tuple) -> dict:
    """
    Lig genelinde 11 fonksiyonel rol istatistikleri:
    - coverage_rate: kaç % oyuncu o rolde ≥0.70 skora sahip
    - avg_score: lig ortalaması
    - net_rating_corr: role skoru ile NET_RATING korelasyonu (kazanma etkisi)

    2026-07: girdisi (_load_scores(), sabit merged parquet) sezon içinde
    değişmediği halde bu endpoint önbelleksizdi — compute_role_vec'in
    oyuncu başına .iloc döngüsü her istekte ~600-1100ms'ye mal oluyordu
    (Lineups sayfasındaki en yavaş çağrı, top_lineup_compat/duo_compat gibi
    zaten lru_cache'li komşularının çok üzerinde). Aynı önbellekleme deseni
    (bkz. _load_duo_compat/_load_lineup_compat) buraya da uygulandı.
    """
    from roles import ROLE_SLOTS, compute_role_vec
    season = key[0]
    df = _load_scores()
    qualified = df[df["GP"].fillna(0) >= 35].copy().reset_index(drop=True)

    # NET_RATING için merged dosyasına bak
    merged_p = season_data.season_file(season, "merged_bref")
    if not merged_p.exists():
        merged_p = season_data.season_file(season, "merged")
    if merged_p.exists():
        merged = pd.read_parquet(merged_p, columns=["PLAYER_NAME", "NET_RATING", "BPM"])
        qualified = qualified.merge(merged[["PLAYER_NAME","NET_RATING","BPM"]],
                                    on="PLAYER_NAME", how="left", suffixes=("","_m"))
        if "NET_RATING_m" in qualified.columns:
            qualified["NET_RATING"] = qualified["NET_RATING"].fillna(qualified["NET_RATING_m"])

    role_matrix = np.array(
        [compute_role_vec(dict(qualified.iloc[i])) for i in range(len(qualified))],
        dtype=np.float32,
    )  # (n_players, 11)

    has_net = "NET_RATING" in qualified.columns
    net_arr = qualified["NET_RATING"].fillna(0).values.astype(np.float32) if has_net else None

    stats = []
    for j, slot in enumerate(ROLE_SLOTS):
        col = role_matrix[:, j]
        coverage_rate = float((col >= 0.70).mean())
        avg_score     = float(col.mean())
        if has_net and net_arr is not None and col.std() > 0:
            corr = float(np.corrcoef(col, net_arr)[0, 1])
        else:
            corr = 0.0
        stats.append({
            "slot":          slot,
            "coverage_rate": round(coverage_rate, 3),
            "avg_score":     round(avg_score, 3),
            "net_corr":      round(corr, 3),
            "n_players":     int((col >= 0.70).sum()),
        })

    # Kazanmaya en çok katkı sağlayan roller (net_corr'a göre sıralı)
    stats_sorted = sorted(stats, key=lambda x: -x["net_corr"])

    return {
        "season": season,
        "n_qualified": len(qualified),
        "roles": stats,
        "by_impact": [s["slot"] for s in stats_sorted],
    }


@app.get("/api/role-stats")
def get_role_stats():
    return _load_role_stats()


@app.get("/api/seasons")
def get_seasons():
    """Mevcut sezonlar: güncel sezon başta, sonra skor dosyası olan eski
    sezonlar (yeni sezon gelince 2025-26 dahil), sonra tarihsel tablo.
    `current`: frontend'in varsayılan sezonu (eskiden "2025-26" sabitti)."""
    current = season_data.current_season()
    seasons = [current] if season_data.season_file(current, "player_scores").exists() else []
    for s in season_data.scored_seasons():
        if s not in seasons:
            seasons.append(s)
    df = _load_historical()
    if not df.empty:
        for s in sorted(df["SEASON"].unique().tolist(), reverse=True):
            if s not in seasons:
                seasons.append(s)
    return {"seasons": seasons, "current": current}


_HIST_EXTRA = ["STL","BLK","FG_PCT","FG3_PCT","TEAM_ABBREVIATION","overall_score","primary_arch","POSITION"]

@app.get("/api/historical/{season}")
def get_historical(
    season: str,
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    sort_col: str = Query("overall_score", description="Sıralama kolonu"),
    sort_asc: bool = Query(False),
    position: Optional[str] = Query(None),
    arch: Optional[str] = Query(None, description="primary_arch filtre"),
    team: Optional[str] = Query(None),
    min_gp: Optional[int] = Query(None, ge=0),
):
    """Tarihsel sezon oyuncu listesi — güncel sezon dahil."""
    # Güncel sezon için güncel player_scores kullan (versatility vb. dahil)
    if season == season_data.current_season():
        df = _load_scores().copy()
        df["SEASON"] = season
    else:
        # 2013-14+ tracking-era sezonlar için zengin percentile veri varsa
        # (fetch_full_season + build_score_table ile üretilmiş) onu kullan —
        # yoksa eski boolean historical__labeled.parquet yoluna düş.
        rich = _load_scores_for_season(season)
        if rich is not None:
            df = rich.copy()
            df["SEASON"] = season
        else:
            hist = _load_historical()
            df = hist[hist["SEASON"] == season].copy()
            if df.empty:
                raise HTTPException(404, f"Season {season} not found")
            # hist_Base'den ek stat sütunlarını merge et (STL, BLK, FG_PCT, FG3_PCT)
            base_stats = _load_hist_base_stats(season)
            if not base_stats.empty and "PLAYER_ID" in df.columns:
                missing_cols = [c for c in base_stats.columns if c != "PLAYER_ID" and c not in df.columns]
                if missing_cols:
                    df = df.merge(base_stats[["PLAYER_ID"] + missing_cols], on="PLAYER_ID", how="left")

    pool = len(df)
    if search:
        df = _search_player(df, search)
    if position and "POSITION" in df.columns:
        df = df[df["POSITION"].fillna("").astype(str).str.upper() == position.upper()]
    if team and "TEAM_ABBREVIATION" in df.columns:
        df = df[df["TEAM_ABBREVIATION"].fillna("").astype(str).str.upper() == team.upper()]
    if min_gp is not None and "GP" in df.columns:
        df = df[df["GP"] >= min_gp]
    arch_counts, arch_total = _arch_counts(df), len(df)
    if arch and "primary_arch" in df.columns:
        df = df[df["primary_arch"].fillna("").astype(str).str.lower() == arch.lower()]

    # Zengin percentile veri (2025-26 VEYA tracking-era backfill) score_
    # sütunlarından bileşen listesi kurar; eski boolean tarihsel sezonlar
    # kendi True/False sütunlarından kurar.
    if any(c.startswith("score_") for c in df.columns):
        score_cols = {c.replace("score_",""): c for c in df.columns if c.startswith("score_") and c.replace("score_","") in COMP_COLS}
        df["Bileşenler"] = df.apply(
            lambda r: " | ".join(cn for cn, sc in score_cols.items() if float(r.get(sc, 0) or 0) >= 0.50), axis=1)
    else:
        comp_avail = [c for c in COMP_COLS if c in df.columns]
        df["Bileşenler"] = df.apply(
            lambda r: " | ".join(c for c in comp_avail if r.get(c, False)), axis=1)

    base_cols = ["PLAYER_NAME","GP","MIN","PTS","REB","AST","STL","BLK","FGA","FG_PCT","FG3A","FG3_PCT","Bileşenler"]
    extra = ["overall_score","primary_arch","TEAM_ABBREVIATION","POSITION"]
    score_cols = [c for c in df.columns if c.startswith("score_")]
    keep = [c for c in base_cols + extra if c in df.columns] + score_cols

    total = len(df)

    # Sıralama
    valid_sort = sort_col if sort_col in df.columns else (
        "overall_score" if "overall_score" in df.columns else "PTS"
    )
    df = df.sort_values(valid_sort, ascending=sort_asc, na_position="last")

    # data_era: hangi metrik setinin kullanıldığını UI'a bildir
    def _data_era(s: str) -> str:
        try:
            year = int(s.split("-")[0])
        except (ValueError, IndexError):
            return "classic"
        if year >= 2015:
            return "tracking"    # hustle + tracking (2015-16+)
        if year >= 2013:
            return "hustle"      # tracking ama hustle yok (2013-16 arası)
        return "classic"         # sadece box-score + advanced (1983-2013)

    return {
        "season":   season,
        "total":    total,
        "pool":     pool,
        "arch_counts": arch_counts,
        "arch_total": arch_total,
        "data_era": _data_era(season),
        "players":  _safe(df[keep].iloc[offset: offset + limit]),
    }


# ─── "Rewrite History" — gerçek takvim + takım gücü ───────────────────────────
# bkz. src/fetch_schedules.py modül docstring'i: nba_api'nin LeagueGameFinder
# (takvim) ve leaguedashplayerstats (hist_merged'in kaynağı) kısaltmaları
# 1996-97 sınırında tutarsız olduğu için schedule.parquet ZATEN normalize
# edilmiş halde yazıldı (bkz. fetch_schedules._normalize_abbrev) — burada ek
# bir eşleme gerekmiyor.

@lru_cache(maxsize=60)
def _load_schedule(season: str) -> pd.DataFrame:
    p = DATA / f"{season}__schedule.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


@lru_cache(maxsize=60)
def _team_win_pcts(season: str) -> dict:
    """Sezonun {TEAM_ABBREVIATION: {wins, losses, win_pct}} sözlüğü —
    doğrudan schedule.parquet'ten türetilir (her takımın WL satırlarını say).
    2026-08 düzeltme: önceden 1996-97+ için {season}__hist_merged.parquet
    kullanıyordu, ama o dosyalar data/*'ün "ham ara önbellek" kısmında kaldı
    (git'e force-add edilmedi, bkz. CLAUDE.md data/ notu) — Railway'de HİÇ
    yoktu, bu yüzden Board Challenge/Rewrite History'de 1995-96 dışındaki
    (yalnızca team_wins.parquet'i force-add edilmiş pre-1996 sezonlar
    çalışıyordu) tüm sezonlarda takım listesi boş geliyordu. schedule.parquet
    HER sezon için zaten force-add edilmiş (Rewrite History'nin kendisi ona
    bağımlı) — win/loss'u da oradan saymak hem üretim ortamında her zaman
    veri garantiliyor hem de tek bir kod yolu, hem de daha doğru (takım
    seviyesinde sayılıyor, mid-season trade edilen oyuncuların kısmi W/L'i
    karışmıyor — bkz. eski yorum: GSW 2015-16 artık tam 73-9, önceden 73-8
    çıkıyordu)."""
    sched = _load_schedule(season)
    if sched.empty:
        return {}
    out = {}
    for abbr, grp in sched.groupby("TEAM_ABBREVIATION"):
        wins = int((grp["WL"] == "W").sum())
        losses = int((grp["WL"] == "L").sum())
        if wins + losses > 0:
            out[abbr] = {"wins": wins, "losses": losses, "win_pct": wins / (wins + losses)}
    return out


@app.get("/api/historical/{season}/teams")
def get_historical_teams(season: str):
    """'Rewrite History' — bir sezonun gerçek takım listesi + galibiyet yüzdesi.
    Takım-seçim kartları için (bkz. docs/online-architecture-review-and-roadmap.md
    ve 2026-08 plan dosyası)."""
    wp = _team_win_pcts(season)
    if not wp:
        raise HTTPException(404, f"No team standings for season {season}")
    teams = [
        {"abbr": ab, "wins": v["wins"], "losses": v["losses"], "win_pct": round(v["win_pct"], 4)}
        for ab, v in wp.items()
    ]
    teams.sort(key=lambda t: t["win_pct"], reverse=True)
    return {"season": season, "teams": teams}


@app.get("/api/historical/{season}/team/{abbr}/schedule")
def get_historical_team_schedule(season: str, abbr: str):
    """'Rewrite History' — bir takımın o sezonki GERÇEK 82 maçlık takvimi
    (rakip, ev/deplasman, gerçek skor + rakibin o sezonki win_pct'i). Frontend
    bunu extras.realSchedule'a çevirip seasonSim.js'in gerçek-takvim yoluna
    besliyor (bkz. plan: OPP_MEAN/OPP_STD'ye z-score ile oturtma orada yapılıyor,
    burada sadece ham win_pct + lig ortalama/std döndürülüyor)."""
    sched = _load_schedule(season)
    if sched.empty:
        raise HTTPException(404, f"No schedule data for season {season}")
    abbr = abbr.upper()
    team_games = sched[sched["TEAM_ABBREVIATION"] == abbr].reset_index(drop=True)
    if team_games.empty:
        raise HTTPException(404, f"Team {abbr} not found in {season} schedule")

    wp = _team_win_pcts(season)
    pct_series = pd.Series([v["win_pct"] for v in wp.values()])
    league_mean = float(pct_series.mean()) if not pct_series.empty else 0.5
    league_std = float(pct_series.std()) if len(pct_series) > 1 else 0.15
    # 2026-08 "üst seviye simülasyon" şablonu: gerçek takımın o sezonki lig
    # sırası — frontend "Standing in for" bandında bağlam vermek için kullanır.
    ranked = sorted(wp.items(), key=lambda kv: kv[1]["win_pct"], reverse=True)
    league_rank = next((i + 1 for i, (ab, _) in enumerate(ranked) if ab == abbr), None)

    games = []
    for i, r in team_games.iterrows():
        opp = r["OPP_ABBREVIATION"]
        opp_wp = wp.get(opp, {}).get("win_pct", league_mean)
        games.append({
            "game_num": i + 1,
            "date": r["GAME_DATE"],
            "opponent": opp,
            "is_home": bool(r["IS_HOME"]),
            "won": r["WL"] == "W",
            "team_pts": int(r["PTS"]),
            "opp_pts": int(r["OPP_PTS"]),
            "opp_win_pct": round(opp_wp, 4),
        })

    team_wp = wp.get(abbr, {})
    return {
        "season": season, "team": abbr,
        "wins": team_wp.get("wins"), "losses": team_wp.get("losses"),
        "league_rank": league_rank, "league_size": len(wp),
        "league_mean_win_pct": round(league_mean, 4),
        "league_std_win_pct": round(league_std, 4),
        "games": games,
    }


# ─── Tarihsel sezon: boolean-tabanlı duo/lineup uyumu ─────────────────────────

def _bool_duo_compat(df_season: pd.DataFrame, top_n: int = 100) -> list[dict]:
    """
    Tarihsel sezon için boolean bileşen vektörlerinden duo uyumu hesaplar.
    Skor vektörü olmadığı için 0/1 bileşen bayrakları kullanılır.
    """
    comp_avail = [c for c in COMP_COLS if c in df_season.columns]
    if not comp_avail:
        return []

    df = df_season[df_season["GP"] >= 20].reset_index(drop=True) if "GP" in df_season.columns else df_season.reset_index(drop=True)
    mat = df[comp_avail].fillna(0).values.astype(float)   # (n, n_comp)
    names  = df["PLAYER_NAME"].tolist()
    teams  = df["TEAM_ABBREVIATION"].tolist() if "TEAM_ABBREVIATION" in df.columns else [""] * len(df)

    # Baskın arketip: en çok core bileşen veya versatility_score
    core_avail = [c for c in CORE if c in comp_avail]

    rows = []
    n = len(df)
    from itertools import combinations as comb
    for i, j in comb(range(n), 2):
        v1, v2 = mat[i], mat[j]
        union      = np.maximum(v1, v2)
        coverage   = float(union.mean())
        complement = float((v1 != v2).mean())  # farklı bileşen oranı
        duo_score  = 0.55 * coverage + 0.45 * complement
        n_strong   = int(union.sum())
        rows.append({
            "Oyuncu_1":    names[i],
            "Takım_1":     teams[i],
            "Oyuncu_2":    names[j],
            "Takım_2":     teams[j],
            "Kapsama":     round(coverage, 3),
            "Tamamlama":   round(complement, 3),
            "Uyum_Skoru":  round(duo_score, 3),
            "Ortak_Rol":   n_strong,
        })

    rows.sort(key=lambda x: -x["Uyum_Skoru"])
    return rows[:top_n]


def _bool_lineup_compat(df_season: pd.DataFrame, top_n: int = 50) -> list[dict]:
    """Tarihsel sezon için boolean vektörden en iyi 5'liler."""
    comp_avail = [c for c in COMP_COLS if c in df_season.columns]
    if not comp_avail or len(df_season) < 5:
        return []

    df = df_season[df_season["GP"] >= 20].reset_index(drop=True) if "GP" in df_season.columns else df_season.reset_index(drop=True)
    # top-30 versatility_score veya GP*MIN'e göre havuz
    if "versatility_score" in df.columns:
        pool = df.nlargest(30, "versatility_score").reset_index(drop=True)
    else:
        pool = df.head(30).reset_index(drop=True)

    mat   = pool[comp_avail].fillna(0).values.astype(float)
    names = pool["PLAYER_NAME"].tolist()
    n_comp = len(comp_avail)

    from itertools import combinations as comb
    combos = list(comb(range(len(pool)), 5))
    idx_arr = np.array(combos)
    max_sc  = mat[idx_arr].max(axis=1)   # (n_combos, n_comp)

    coverage = max_sc.mean(axis=1)
    depth    = (max_sc >= 0.5).sum(axis=1) / n_comp
    ls       = 0.60 * coverage + 0.40 * depth

    top_idx = np.argsort(-ls)[:top_n]
    rows = []
    for i in top_idx:
        cidx = combos[i]
        ms   = max_sc[i]
        rows.append({
            "Oyuncu_1":   names[cidx[0]],
            "Oyuncu_2":   names[cidx[1]],
            "Oyuncu_3":   names[cidx[2]],
            "Oyuncu_4":   names[cidx[3]],
            "Oyuncu_5":   names[cidx[4]],
            "Kapsama":    round(float(coverage[i]), 3),
            "Derinlik":   round(float(depth[i]), 3),
            "Uyum_Skoru": round(float(ls[i]), 3),
            "Guclu_Rol":  int((ms >= 0.5).sum()),
        })
    return rows


@app.get("/api/historical/{season}/duo-compat")
def get_historical_duo(season: str, limit: int = Query(50, ge=1, le=200)):
    rich = _season_scores(season)
    if rich is not None:
        df = rich.copy()
    else:
        df = _load_historical()
        df = df[df["SEASON"] == season]
    if df.empty:
        raise HTTPException(404, f"Season {season} not found")
    rows = _bool_duo_compat(df, top_n=limit)
    return {"season": season, "total": len(rows), "duos": rows}


@app.get("/api/historical/{season}/lineup-compat")
def get_historical_lineup(season: str, limit: int = Query(30, ge=1, le=100)):
    rich = _season_scores(season)
    if rich is not None:
        df = rich.copy()
    else:
        df = _load_historical()
        df = df[df["SEASON"] == season]
    if df.empty:
        raise HTTPException(404, f"Season {season} not found")
    rows = _bool_lineup_compat(df, top_n=limit)
    return {"season": season, "total": len(rows), "lineups": rows}


# ─── G-League endpoints ───────────────────────────────────────────────────────

@app.get("/api/gleague/seasons")
def get_gleague_seasons():
    return {"seasons": _league_seasons("gleague")}


@app.get("/api/gleague/players")
def get_gleague_players(
    season:   str = Query("2025-26"),
    search:   Optional[str] = Query(None),
    team:     Optional[str] = Query(None),
    position: Optional[str] = Query(None),
    arch:     Optional[str] = Query(None),
    tier:     Optional[str] = Query(None, description="Prospect tier filtre (Elite Prospect|First-Round|Rotation Upside|Developmental|Longshot)"),
    min_gp:   Optional[int] = Query(None, ge=0, description="Minimum oynanan maç"),
    min_age:  Optional[float] = Query(None, ge=0),
    max_age:  Optional[float] = Query(None, ge=0),
    sort_by:  str = Query("overall_score"),
    limit:    int = Query(80, ge=1, le=500),
    offset:   int = Query(0, ge=0),
):
    try:
        df = _load_gleague_scores(season).copy()
    except FileNotFoundError:
        return {"coming_soon": False, "players": [], "total": 0,
                "message": "Run python src/fetch_gleague.py to fetch G-League data"}

    pool = len(df)
    groups = sorted(df["TEAM_ABBREVIATION"].dropna().astype(str).unique().tolist()) if "TEAM_ABBREVIATION" in df.columns else []
    if search:
        df = _search_player(df, search)
    if team and "TEAM_ABBREVIATION" in df.columns:
        df = df[df["TEAM_ABBREVIATION"].str.upper() == team.upper()]
    if position:
        pos_upper = position.upper()
        if pos_upper in ("PG", "SG", "SF", "PF", "C") and "POS5" in df.columns:
            df = df[df["POS5"] == pos_upper]
        elif "POSITION" in df.columns:
            df = df[df["POSITION"].str.contains(position, case=False, na=False)]
    if tier and "prospect_tier" in df.columns:
        df = df[df["prospect_tier"].str.lower() == tier.lower()]
    if min_gp is not None and "GP" in df.columns:
        df = df[df["GP"] >= min_gp]
    if min_age is not None and "AGE" in df.columns:
        df = df[df["AGE"] >= min_age]
    if max_age is not None and "AGE" in df.columns:
        df = df[df["AGE"] <= max_age]

    # Arketip sayıları arketip filtresinden önce (bkz. _arch_counts)
    arch_counts, arch_total = _arch_counts(df), len(df)
    if arch:
        df = df[df["primary_arch"].str.lower() == arch.lower()]

    valid_sort = sort_by if sort_by in df.columns else "overall_score"
    df = df.sort_values(valid_sort, ascending=False, na_position="last")

    total = len(df)
    page  = df.iloc[offset: offset + limit]
    return {"total": total, "offset": offset, "limit": limit, "pool": pool,
            "arch_counts": arch_counts, "arch_total": arch_total, "teams": groups,
            "players": _safe(page)}


@app.get("/api/gleague/players/{player_name}/scores")
def get_gleague_player_scores(player_name: str, season: str = "2025-26"):
    try:
        df = _load_gleague_scores(season)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="G-League data not available")

    match = _match_player(df, player_name)
    if match.empty:
        raise HTTPException(status_code=404, detail=f"{player_name} not found in G-League")

    row = match.iloc[0]
    score_cols = [c for c in df.columns if c.startswith("score_")]
    score_cols_core = [c for c in score_cols if c.replace("score_","") in CORE_NOUNS]
    core_scores = {c.replace("score_",""):round(float(row[c]),3) for c in score_cols_core}
    gp = int(row.get("GP", 35)) if pd.notna(row.get("GP")) else 35

    return {
        "name":             row["PLAYER_NAME"],
        "team":             row.get("TEAM_ABBREVIATION",""),
        "position":         row.get("POSITION",""),
        "pos5":             row.get("POS5",""),
        "gp":               gp,
        "pts":              round(float(row["PTS"]),1) if "PTS" in row.index and pd.notna(row.get("PTS")) else None,
        "reb":              round(float(row["REB"]),1) if "REB" in row.index and pd.notna(row.get("REB")) else None,
        "ast":              round(float(row["AST"]),1) if "AST" in row.index and pd.notna(row.get("AST")) else None,
        "primary_arch":     row.get("primary_arch",""),
        "overall_score":    round(float(row["overall_score"]),3) if pd.notna(row.get("overall_score")) else None,
        "overall_pct":      round(float(row["overall_pct"]),3)   if pd.notna(row.get("overall_pct"))   else None,
        "overall_tier":     row.get("overall_tier",""),
        "scores":           core_scores,
        "age":              round(float(row["AGE"]),1) if "AGE" in row.index and pd.notna(row.get("AGE")) else None,
        "prospect":         _prospect_dict(row),
        "confidence_margin": _confidence_margin(gp),
        "league":           "gleague",
    }


@app.get("/api/euroleague/seasons")
def get_euroleague_seasons():
    return {"seasons": _league_seasons("euroleague")}


@app.get("/api/euroleague/players")
def get_euroleague_players(
    season:   str = Query("2025-26"),
    search:   Optional[str] = Query(None),
    team:     Optional[str] = Query(None),
    position: Optional[str] = Query(None),
    arch:     Optional[str] = Query(None),
    tier:     Optional[str] = Query(None, description="Prospect tier filtre (Elite Prospect|First-Round|Rotation Upside|Developmental|Longshot)"),
    min_gp:   Optional[int] = Query(None, ge=0, description="Minimum oynanan maç"),
    min_age:  Optional[float] = Query(None, ge=0),
    max_age:  Optional[float] = Query(None, ge=0, description="Roster yaş filtresi — sunucu-taraflı prospect max_age=20 kapısından BAĞIMSIZ"),
    sort_by:  str = Query("overall_score"),
    limit:    int = Query(80, ge=1, le=500),
    offset:   int = Query(0, ge=0),
):
    try:
        df = _load_euroleague_scores(season).copy()
    except FileNotFoundError:
        return {"coming_soon": False, "players": [], "total": 0,
                "message": "Run python src/fetch_euroleague.py to fetch EuroLeague data"}

    pool = len(df)
    groups = sorted(df["TEAM_ABBREVIATION"].dropna().astype(str).unique().tolist()) if "TEAM_ABBREVIATION" in df.columns else []
    if search:
        df = _search_player(df, search)
    if team and "TEAM_ABBREVIATION" in df.columns:
        df = df[df["TEAM_ABBREVIATION"].str.upper() == team.upper()]
    if position:
        pos_upper = position.upper()
        if pos_upper in ("PG", "SG", "SF", "PF", "C") and "POS5" in df.columns:
            df = df[df["POS5"] == pos_upper]
        elif "POSITION" in df.columns:
            df = df[df["POSITION"].str.contains(position, case=False, na=False)]
    if tier and "prospect_tier" in df.columns:
        df = df[df["prospect_tier"].str.lower() == tier.lower()]
    if min_gp is not None and "GP" in df.columns:
        df = df[df["GP"] >= min_gp]
    if min_age is not None and "AGE" in df.columns:
        df = df[df["AGE"] >= min_age]
    if max_age is not None and "AGE" in df.columns:
        df = df[df["AGE"] <= max_age]

    # Arketip sayıları arketip filtresinden önce (bkz. _arch_counts)
    arch_counts, arch_total = _arch_counts(df), len(df)
    if arch:
        df = df[df["primary_arch"].str.lower() == arch.lower()]

    valid_sort = sort_by if sort_by in df.columns else "overall_score"
    df = df.sort_values(valid_sort, ascending=False, na_position="last")

    total = len(df)
    page  = df.iloc[offset: offset + limit]
    return {"total": total, "offset": offset, "limit": limit, "pool": pool,
            "arch_counts": arch_counts, "arch_total": arch_total, "teams": groups,
            "players": _safe(page)}


@app.get("/api/euroleague/players/{player_name}/scores")
def get_euroleague_player_scores(player_name: str, season: str = "2025-26"):
    try:
        df = _load_euroleague_scores(season)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="EuroLeague data not available")

    match = _match_player(df, player_name)
    if match.empty:
        raise HTTPException(status_code=404, detail=f"{player_name} not found in EuroLeague")

    row = match.iloc[0]
    score_cols = [c for c in df.columns if c.startswith("score_")]
    score_cols_core = [c for c in score_cols if c.replace("score_","") in CORE_NOUNS]
    core_scores = {c.replace("score_",""):round(float(row[c]),3) for c in score_cols_core}
    gp = int(row.get("GP", 30)) if pd.notna(row.get("GP")) else 30

    return {
        "name":             row["PLAYER_NAME"],
        "team":             row.get("TEAM_ABBREVIATION",""),
        "position":         row.get("POSITION",""),
        "pos5":             row.get("POS5",""),
        "gp":               gp,
        "pts":              round(float(row["PTS"]),1) if "PTS" in row.index and pd.notna(row.get("PTS")) else None,
        "reb":              round(float(row["REB"]),1) if "REB" in row.index and pd.notna(row.get("REB")) else None,
        "ast":              round(float(row["AST"]),1) if "AST" in row.index and pd.notna(row.get("AST")) else None,
        "primary_arch":     row.get("primary_arch",""),
        "overall_score":    round(float(row["overall_score"]),3) if pd.notna(row.get("overall_score")) else None,
        "overall_pct":      round(float(row["overall_pct"]),3)   if pd.notna(row.get("overall_pct"))   else None,
        "overall_tier":     row.get("overall_tier",""),
        "scores":           core_scores,
        "age":              round(float(row["AGE"]),1) if "AGE" in row.index and pd.notna(row.get("AGE")) else None,
        "prospect":         _prospect_dict(row),
        "confidence_margin": _confidence_margin(gp),
        "league":           "euroleague",
    }


@app.get("/api/ncaa/seasons")
def get_ncaa_seasons():
    return {"seasons": _league_seasons("ncaa")}


@app.get("/api/ncaa/players")
def get_ncaa_players(
    season:   str = Query("2025-26"),
    search:   Optional[str] = Query(None),
    team:     Optional[str] = Query(None),
    position: Optional[str] = Query(None),
    arch:     Optional[str] = Query(None),
    tier:     Optional[str] = Query(None, description="Prospect tier filtre (Elite Prospect|First-Round|Rotation Upside|Developmental|Longshot)"),
    conference: Optional[str] = Query(None, description="Konferans filtre (CONFERENCE alanı)"),
    min_gp:   Optional[int] = Query(None, ge=0, description="Minimum oynanan maç"),
    min_age:  Optional[float] = Query(None, ge=0),
    max_age:  Optional[float] = Query(None, ge=0),
    sort_by:  str = Query("overall_score"),
    limit:    int = Query(80, ge=1, le=500),
    offset:   int = Query(0, ge=0),
):
    try:
        df = _load_ncaa_scores(season).copy()
    except FileNotFoundError:
        return {"coming_soon": False, "players": [], "total": 0,
                "message": "Run python src/fetch_ncaa.py to fetch NCAA data"}

    pool = len(df)
    groups = sorted(df["CONFERENCE"].dropna().astype(str).unique().tolist()) if "CONFERENCE" in df.columns else []
    if search:
        df = _search_player(df, search)
    if team and "TEAM_ABBREVIATION" in df.columns:
        df = df[df["TEAM_ABBREVIATION"].str.upper() == team.upper()]
    if position:
        pos_upper = position.upper()
        if pos_upper in ("PG", "SG", "SF", "PF", "C") and "POS5" in df.columns:
            df = df[df["POS5"] == pos_upper]
        elif "POSITION" in df.columns:
            df = df[df["POSITION"].str.contains(position, case=False, na=False)]
    if conference and "CONFERENCE" in df.columns:
        df = df[df["CONFERENCE"].str.lower() == conference.lower()]
    if tier and "prospect_tier" in df.columns:
        df = df[df["prospect_tier"].str.lower() == tier.lower()]
    if min_gp is not None and "GP" in df.columns:
        df = df[df["GP"] >= min_gp]
    if min_age is not None and "AGE" in df.columns:
        df = df[df["AGE"] >= min_age]
    if max_age is not None and "AGE" in df.columns:
        df = df[df["AGE"] <= max_age]

    # Arketip sayıları arketip filtresinden önce (bkz. _arch_counts)
    arch_counts, arch_total = _arch_counts(df), len(df)
    if arch:
        df = df[df["primary_arch"].str.lower() == arch.lower()]

    valid_sort = sort_by if sort_by in df.columns else "overall_score"
    df = df.sort_values(valid_sort, ascending=False, na_position="last")

    total = len(df)
    page  = df.iloc[offset: offset + limit]
    return {"total": total, "offset": offset, "limit": limit, "pool": pool,
            "arch_counts": arch_counts, "arch_total": arch_total, "conferences": groups,
            "players": _safe(page)}


@app.get("/api/ncaa/players/{player_name}/scores")
def get_ncaa_player_scores(player_name: str, season: str = "2025-26"):
    try:
        df = _load_ncaa_scores(season)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="NCAA data not available")

    match = _match_player(df, player_name)
    if match.empty:
        raise HTTPException(status_code=404, detail=f"{player_name} not found in NCAA")

    row = match.iloc[0]
    score_cols = [c for c in df.columns if c.startswith("score_")]
    score_cols_core = [c for c in score_cols if c.replace("score_","") in CORE_NOUNS]
    core_scores = {c.replace("score_",""):round(float(row[c]),3) for c in score_cols_core}
    gp = int(row.get("GP", 30)) if pd.notna(row.get("GP")) else 30

    return {
        "name":             row["PLAYER_NAME"],
        "team":             row.get("TEAM_ABBREVIATION",""),
        "conference":       row.get("CONFERENCE",""),
        "class":            row.get("CLASS",""),
        "age":              round(float(row["AGE"]),1) if "AGE" in row.index and pd.notna(row.get("AGE")) else None,
        "position":         row.get("POSITION",""),
        "pos5":             row.get("POS5",""),
        "gp":               gp,
        "pts":              round(float(row["PTS"]),1) if "PTS" in row.index and pd.notna(row.get("PTS")) else None,
        "reb":              round(float(row["REB"]),1) if "REB" in row.index and pd.notna(row.get("REB")) else None,
        "ast":              round(float(row["AST"]),1) if "AST" in row.index and pd.notna(row.get("AST")) else None,
        "primary_arch":     row.get("primary_arch",""),
        "overall_score":    round(float(row["overall_score"]),3) if pd.notna(row.get("overall_score")) else None,
        "overall_pct":      round(float(row["overall_pct"]),3)   if pd.notna(row.get("overall_pct"))   else None,
        "overall_tier":     row.get("overall_tier",""),
        "scores":           core_scores,
        "prospect":         _prospect_dict(row),
        "confidence_margin": _confidence_margin(gp),
        "league":           "ncaa",
    }


# ─── Takım bazlı endpointler ──────────────────────────────────────────────────

@app.get("/api/teams")
def get_teams(season: Optional[str] = None):
    """Belirtilen sezondaki takım listesi (varsayılan: güncel sezon)."""
    season = season or season_data.current_season()
    rich = _season_scores(season)
    if rich is not None:
        df = rich
        col = "TEAM_ABBREVIATION"
    else:
        df = _load_historical()
        df = df[df["SEASON"] == season]
        col = "TEAM_ABBREVIATION"
    if col not in df.columns or df.empty:
        return {"teams": []}
    return {"teams": sorted(df[col].dropna().unique().tolist())}


@app.get("/api/teams/{team}/players")
def get_team_players(team: str, season: Optional[str] = None):
    """Takımın oyuncuları (skor dosyası olan sezonlarda skor vektörleriyle; eski tarihsel için boolean)."""
    season = season or season_data.current_season()
    rich = _season_scores(season)
    if rich is not None:
        df = rich
        df = df[df["TEAM_ABBREVIATION"].str.upper() == team.upper()]
        return _safe(df.sort_values("overall_score", ascending=False))
    else:
        df = _load_historical()
        df = df[(df["SEASON"] == season) & (df["TEAM_ABBREVIATION"].str.upper() == team.upper())]
        comp_avail = [c for c in COMP_COLS if c in df.columns]
        df = df.copy()
        df["Bileşenler"] = df.apply(
            lambda r: " | ".join(c for c in comp_avail if r.get(c, False)), axis=1)
        keep = ["PLAYER_NAME","GP","MIN","PTS","REB","AST","Bileşenler"]
        keep = [c for c in keep if c in df.columns]
        return _safe(df[keep].sort_values("overall_score", ascending=False) if "overall_score" in df.columns else df[keep])


@app.get("/api/teams/{team}/duo-compat")
def get_team_duo_compat(team: str, season: Optional[str] = None):
    """Takım içi duo uyum tablosu (varsayılan: güncel sezon)."""
    season = season or season_data.current_season()
    if season == season_data.current_season():
        df = _load_duo_compat()
        mask = ((df["Takım_1"].str.upper() == team.upper()) &
                (df["Takım_2"].str.upper() == team.upper()))
        result = df[mask].sort_values("Uyum_Skoru", ascending=False)
        return _safe(result)
    else:
        df = _load_historical()
        df = df[(df["SEASON"] == season) & (df["TEAM_ABBREVIATION"].str.upper() == team.upper())]
        rows = _bool_duo_compat(df, top_n=100)
        return rows


@app.get("/api/historical/{season}/player/{player_name}/scores")
def get_historical_player_scores(season: str, player_name: str):
    """Tarihsel sezonda oyuncunun bileşen profili (radar için). Güncel sezon ve skor dosyası olan sezonlar destekli."""
    rich = _season_scores(season)
    if rich is not None:
        df = rich.copy()
        # score_ sütunlarını boolean gibi kullan
        score_cols = [c for c in df.columns if c.startswith("score_")]
        comp_avail = [c.replace("score_","") for c in score_cols if c.replace("score_","") in COMP_COLS]
    else:
        df = _load_historical()
        df = df[df["SEASON"] == season]
        # score_* kolonları sürekli [0,1] percentile — boolean kolon değil
        comp_avail = [c for c in COMP_COLS if f"score_{c}" in df.columns]

    match = _match_player(df, player_name)
    if match.empty:
        raise HTTPException(404, f"{player_name} not found ({season})")
    row = match.iloc[0]

    if rich is not None:
        scores = {c: round(float(row.get(f"score_{c}", 0)), 3) for c in comp_avail}
    else:
        scores = {c: round(float(row.get(f"score_{c}", 0)), 3) for c in comp_avail}
        # Modifier skorları: hist_merged'den on-the-fly hesapla (var olan metriklerle)
        modifier_scores: dict = {}
        active_modifiers: list = []
        try:
            from engine import predict_components, compute_percentiles
            from signatures import COMPONENT_SIGNATURES, MODIFIER_TAGS
            merged_p = DATA / f"{season.replace('/', '-')}__hist_merged.parquet"
            if merged_p.exists():
                mdf = pd.read_parquet(merged_p)
                # FT_RATE türet
                if "FTA" in mdf.columns and "FGA" in mdf.columns:
                    mdf["FT_RATE"] = (mdf["FTA"] / mdf["FGA"].replace(0, pd.NA)).fillna(0)
                mod_sigs = {k: v for k, v in COMPONENT_SIGNATURES.items() if k in MODIFIER_TAGS}
                if mod_sigs:
                    all_m = sorted({m for c in mod_sigs for m in mod_sigs[c]["metrics"]})
                    pct_df = compute_percentiles(mdf, all_m)
                    from engine import score_component
                    for tag in MODIFIER_TAGS:
                        if tag not in mod_sigs:
                            continue
                        s = score_component(pct_df, tag, mod_sigs)
                        # Bu oyuncunun satırını bul
                        p_match = _match_player(mdf, player_name)
                        if p_match.empty:
                            continue
                        idx = p_match.index[0]
                        val = float(s.loc[idx]) if idx in s.index else 0.0
                        if pd.isna(val):
                            val = 0.0
                        modifier_scores[tag] = round(val, 3)
                    thr_def = 0.70
                    active_modifiers = [t for t, v in modifier_scores.items() if v >= thr_def]
        except Exception:
            pass

    overall = row.get("overall_score", None)
    primary = row.get("primary_arch", "")
    pos_raw = str(row.get("POSITION","") or "")
    def _stat(col):
        v = row.get(col)
        return round(float(v), 1) if v is not None and pd.notna(v) else None

    _gp_val = int(row.get("GP", 70)) if pd.notna(row.get("GP", 70)) else 70
    result = {
        "name":               row["PLAYER_NAME"],
        "season":             season,
        "team":               row.get("TEAM_ABBREVIATION",""),
        "position":           pos_raw,
        "gp":                 _gp_val,
        "pts":                _stat("PTS"),
        "reb":                _stat("REB"),
        "ast":                _stat("AST"),
        "bpm":                _stat("BPM"),
        "scores":             scores,
        "overall_score":      round(float(overall),3) if overall is not None and pd.notna(overall) else None,
        "primary_arch":       primary if isinstance(primary, str) else "",
        "confidence_margin":  _confidence_margin(_gp_val),
    }
    if rich is None:
        result["modifier_scores"]  = modifier_scores
        result["active_modifiers"] = active_modifiers
    return result


@app.post("/api/historical/{season}/lineup-compat/custom")
def post_historical_custom_lineup(season: str, body: dict):
    """Tarihsel sezon için özel 5'li lineup uyumu. Body: {players: [name, ...]}"""
    names = body.get("players", [])
    if len(names) < 2:
        raise HTTPException(400, "En az 2 oyuncu gerekli")

    rich = _season_scores(season)
    if rich is not None:
        df = rich.copy()
    else:
        hist = _load_historical()
        df = hist[hist["SEASON"] == season].copy()
        if df.empty:
            raise HTTPException(404, f"Season {season} not found")

    score_cols = [c for c in df.columns if c.startswith("score_") and c.replace("score_","") in ALL_COMP_COLS]
    matched = []
    for name in names:
        hit = _match_player(df, name)
        if not hit.empty:
            matched.append(hit.iloc[0])

    if len(matched) < 2:
        raise HTTPException(404, "Players not found in dataset")

    from roles import compute_role_vec, ROLE_SLOTS
    players_out = []
    for row in matched:
        sc = {c.replace("score_",""): round(float(row.get(c,0)),3) for c in score_cols if pd.notna(row.get(c))}
        players_out.append({
            "name":         row["PLAYER_NAME"],
            "team":         row.get("TEAM_ABBREVIATION",""),
            "primary_arch": row.get("primary_arch",""),
            "overall_score": round(float(row["overall_score"]),3) if pd.notna(row.get("overall_score")) else None,
            "scores":       sc,
        })

    # Coverage hesabı — score_* tabanlı
    comp_avail = list({c.replace("score_","") for c in score_cols})
    import numpy as np
    mat = np.array([[float(row.get(f"score_{c}",0) or 0) for c in comp_avail] for row in matched])
    max_cov = mat.max(axis=0)
    coverage = float(max_cov.mean())
    depth    = float((max_cov >= 0.50).mean())
    lineup_score = round(0.60 * coverage + 0.40 * depth, 3)

    pillar_keys = {
        "Creation":  ["Engine","Ecosystem","Hub","Creator","Initiator"],
        "Spacing":   ["Spacer","3-and-D","Stretch","Gravity","Three-Level"],
        "Defense":   ["Anchor","Stopper","Force"],
        "Finishing": ["Finisher","Rim Runner","Force","Slashing"],
    }
    pillar_breakdown = {}
    for pillar, comps in pillar_keys.items():
        vals = [float(row.get(f"score_{c}", 0) or 0) for row in matched for c in comps if f"score_{c}" in df.columns]
        pillar_breakdown[pillar] = round(max(vals) if vals else 0, 3)

    ball_dom = sum(
        1 for row in matched
        if max(float(row.get("score_Engine",0) or 0)*1.05, float(row.get("score_Ecosystem",0) or 0)) >= 0.80
    )
    role_fit = max(0.0, 1.0 - max(0, (ball_dom - 1) * 0.15))
    pillar_breakdown["Role Fit"] = round(role_fit, 3)

    return {
        "season":          season,
        "players":         players_out,
        "lineup_score":    lineup_score,
        "coverage":        round(coverage, 3),
        "pillar_breakdown": pillar_breakdown,
        "role_fit":        round(role_fit, 3),
        "n_matched":       len(matched),
    }


# ── Franchise geçmişi: modern kısaltma → tarihsel kısaltmalar ─────────────────
# Her giriş: (ilk_sezon_yılı, son_sezon_yılı, tarihsel_kısaltma)
_FRANCHISE_HISTORY: dict[str, list[tuple[int,int,str]]] = {
    "BKN": [(1967,2011,"NJN")],                          # New Jersey Nets
    "OKC": [(1967,2007,"SEA")],                          # Seattle SuperSonics
    "NOP": [(2002,2004,"NOH"),(2005,2006,"NOK"),(2007,2013,"NOH")],  # NO Hornets/OKC Hornets
    "MEM": [(1995,2000,"VAN")],                          # Vancouver Grizzlies
    "CHA": [(1988,2001,"CHH"),(2004,2013,"CHA")],        # Charlotte Hornets / Bobcats
    "UTA": [(1974,1978,"NOJ")],                          # New Orleans Jazz → Utah
    "WAS": [(1961,1996,"WSB"),(1997,2000,"WAS")],        # Washington Bullets
    "SAC": [(1972,1984,"KCK"),(1984,1984,"KCO")],        # Kansas City Kings
    "LAC": [(1970,1977,"BUF"),(1978,1983,"SDC")],        # Buffalo/SD Clippers
    "GSW": [(1962,1970,"SFW"),(1971,1971,"GSW")],        # SF/GS Warriors
    "DAL": [],  # her zaman DAL
    "DEN": [],
}

# Tarihsel kısaltma → modern kısaltma (ters tablo)
_HIST_TO_MODERN: dict[str, str] = {}
for _modern, _entries in _FRANCHISE_HISTORY.items():
    for _s, _e, _hist in _entries:
        _HIST_TO_MODERN[_hist] = _modern


def _resolve_abbrev(modern: str, season: str) -> list[str]:
    """Modern kısaltmayı (BKN) verilen sezondaki gerçek kısaltmaya (NJN) çevirir."""
    try:
        year = int(season[:4])
    except ValueError:
        return [modern]
    entries = _FRANCHISE_HISTORY.get(modern, [])
    for start, end, hist in entries:
        if start <= year <= end:
            return [hist]
    return [modern]


def _gp_filter(df: pd.DataFrame, min_gp: int = 15) -> pd.DataFrame:
    """GP veya G kolonuyla filtrele (BBref 'G', nba_api 'GP')."""
    col = next((c for c in ["GP","G"] if c in df.columns), None)
    if col:
        df = df[df[col].fillna(0) >= min_gp]
    return df


@app.get("/api/game/seasons")
def game_seasons():
    """Mevcut tüm sezonlar — oyun için (güncel + tarihsel)."""
    _auto_invalidate()
    seasons = [season_data.current_season()]
    for s in season_data.scored_seasons():
        if s not in seasons:
            seasons.append(s)
    hist = _load_historical()
    if not hist.empty and "SEASON" in hist.columns:
        hist_seasons = sorted(hist["SEASON"].unique().tolist(), reverse=True)
        seasons.extend(hist_seasons)
    return {"seasons": seasons}


@app.get("/api/game/teams")
def game_teams(season: Optional[str] = Query(None)):
    """Belirtilen sezonda veri olan takımlar.
    Tarihsel kısaltmalar (NJN, SEA…) modern karşılıklarına (BKN, OKC…) çevrilir."""
    _auto_invalidate()
    season = season or season_data.current_season()
    rich = _season_scores(season)
    if rich is not None:
        df = rich
        if df.empty or "TEAM_ABBREVIATION" not in df.columns:
            return {"teams": []}
        raw = df["TEAM_ABBREVIATION"].dropna().unique().tolist()
    else:
        df = _load_historical()
        if df.empty or "TEAM_ABBREVIATION" not in df.columns:
            return {"teams": []}
        df = df[df["SEASON"] == season]
        df = _gp_filter(df, 10)
        raw = df["TEAM_ABBREVIATION"].dropna().unique().tolist()

    # Multi-team sözde-takımları (2TM/3TM/TOT — sezon içi takas totali) çıkar;
    # bunlar game_players'da filtrelendiği için "no data" respin'e yol açıyordu.
    _multi = {"2TM", "3TM", "4TM", "5TM", "TOT"}
    raw = [t for t in raw if str(t).upper() not in _multi]

    # Tarihsel kısaltmalar → modern kısaltmalar
    modern = sorted({_HIST_TO_MODERN.get(t, t) for t in raw})
    return {"teams": modern}


def _timeless_cutoff(overall_series, n: int = 2, floor: float = 0.80) -> float:
    """TIMELESS hibrit eşiği: sezonun en iyi n oyuncusu VE overall >= floor.
    Eşik = max(floor, n. en yüksek overall). Düşük tavanlı sezon (2001-02 max
    0.756) → floor'a takılır, hiç timeless çıkmaz. Şişik sezon (1984-85) →
    yalnız gerçek top-n timeless olur (sabit eşikteki aşırı-cömertlik biter)."""
    vals = overall_series.dropna().sort_values(ascending=False)
    if len(vals) == 0:
        return 1.0
    nth = float(vals.iloc[min(n, len(vals)) - 1])
    return max(floor, nth)


@app.get("/api/game/players")
def game_players(season: Optional[str] = Query(None), team: str = Query("")):
    """Oyun için oyuncu listesi. Modern takım adı (BKN) tarihsel karşılığa (NJN)
    otomatik çevrilir; score_* kolonları + is_timeless bayrağı döner."""
    _auto_invalidate()
    season = season or season_data.current_season()
    rich = _season_scores(season)
    if rich is not None:
        full = rich.copy()
        full = _gp_filter(full, 20)
        tl_cutoff = _timeless_cutoff(full["overall_score"]) if "overall_score" in full.columns else 1.0
        df = full[full["TEAM_ABBREVIATION"].str.upper() == team.upper()] if team else full
    else:
        # _load_historical() lru_cache'li (tek DataFrame, tüm process boyunca
        # aynı obje) — burada .copy() ETMEMEK önemli: Rewrite History'nin
        # buildLeague()'i AYNI sezon için 29 arka plan takımını PARALEL
        # çekiyor (bkz. leagueSim.js), her biri bu endpoint'e düşüyor.
        # Önceden her istek TÜM 16k+ satırlık tarihsel tabloyu kopyalıyordu —
        # 29 eşzamanlı istek = 29 eşzamanlı tam-tablo kopyası, Railway'in
        # 512MB limitini OOM'a götüren asıl sebep buydu. Aşağıdaki boolean-mask
        # filtreleri (SEASON==season, TEAM_ABBREVIATION dışlama) zaten YENİ,
        # bağımsız (küçük, ~sezon-havuzu boyutunda) DataFrame'ler üretiyor —
        # ayrıca kopyalamaya gerek yok. Mutasyon güvenliği için asıl .copy()
        # zaten aşağıda (df = df.copy(), filtrelerden SONRA, küçük havuzda).
        full = _load_historical()
        full = full[full["SEASON"] == season]
        # Multi-team (2TM/3TM/TOT) satırlarını filtrele — sadece per-takım satırları kalsın
        _multi = {"2TM","3TM","4TM","TOT"}
        if "TEAM_ABBREVIATION" in full.columns:
            full = full[~full["TEAM_ABBREVIATION"].str.upper().isin(_multi)]
        full = _gp_filter(full, 10)
        # Sezonun tam havuzundan timeless eşiği (takım filtresinden ÖNCE)
        tl_cutoff = _timeless_cutoff(full["overall_score"]) if "overall_score" in full.columns else 1.0
        df = full
        if team and "TEAM_ABBREVIATION" in df.columns:
            hist_abbrevs = [a.upper() for a in _resolve_abbrev(team.upper(), season)]
            df = df[df["TEAM_ABBREVIATION"].str.upper().isin(hist_abbrevs)]
        # hist_Base'den eksik stat sütunlarını merge et (FG3_PCT, FG_PCT, STL, BLK)
        base_stats = _load_hist_base_stats(season)
        if not base_stats.empty and "PLAYER_ID" in df.columns:
            missing_cols = [c for c in base_stats.columns if c != "PLAYER_ID" and c not in df.columns]
            if missing_cols:
                df = df.merge(base_stats[["PLAYER_ID"] + missing_cols], on="PLAYER_ID", how="left")

    # VERSATILE eşiği (takım filtresinden ÖNCE, tam havuzdan) — modern
    # score_Versatile (0-1), tarihsel versatility_score (0-9 skala) farklı
    # kolonlar; ikisi de havuzun üst ~%15'i versatile sayılır.
    _vcol = "score_Versatile" if "score_Versatile" in full.columns else (
        "versatility_score" if "versatility_score" in full.columns else None)
    v_cut = float(full[_vcol].quantile(0.85)) if _vcol and full[_vcol].notna().any() else None

    df = df.copy()
    # NaN pozisyonları doldur, POS5 hesapla
    df = _fill_position_from_components(df)
    df["POS5"] = _assign_pos5(df)
    # İkincil mevki: BBref POS_SECONDARY (gerçek "SG-PG"/"PF-C" verisi) varsa
    # onu kullan, yoksa stat-heuristik (asist→guard, blok/boy→C ikincil).
    _sec_heur = _assign_secondary_pos(df, df["POS5"])
    if "POS_SECONDARY" in df.columns:
        _bref_sec = df["POS_SECONDARY"].astype(str).str.strip().str.upper()
        _valid = _bref_sec.isin(["PG", "SG", "SF", "PF", "C"])
        df["POS5_SECONDARY"] = _bref_sec.where(_valid, _sec_heur)
    else:
        df["POS5_SECONDARY"] = _sec_heur
    # İkincil primary'yle aynıysa temizle (tek pozisyonluk oyuncu)
    df.loc[df["POS5_SECONDARY"] == df["POS5"], "POS5_SECONDARY"] = ""
    # TIMELESS: hibrit (sezon top-2 + taban 0.80) — frontend bunu okur
    if "overall_score" in df.columns:
        df["is_timeless"] = (df["overall_score"] >= tl_cutoff).astype(bool)
    # VERSATILE: havuzun üst ~%15'i (FLEX + tag) — frontend bunu okur
    if _vcol and v_cut is not None and _vcol in df.columns:
        df["is_versatile"] = (df[_vcol].fillna(-1) >= v_cut).astype(bool)

    score_cols = [c for c in df.columns if c.startswith("score_")]
    keep = ["PLAYER_ID", "PLAYER_NAME", "primary_arch", "overall_score", "POSITION", "POS5",
            "POS5_SECONDARY", "TEAM_ABBREVIATION", "GP", "G", "MIN", "PTS", "REB", "AST",
            "STL", "BLK", "TOV", "FG3_PCT", "is_timeless", "is_versatile"] + score_cols
    keep = [c for c in keep if c in df.columns]

    df = df[keep].copy()
    if "overall_score" in df.columns:
        df = df.sort_values("overall_score", ascending=False, na_position="last")

    limit = 20 if team else 60
    return {"players": _safe(df.head(limit))}


@app.get("/api/players/{player_name}/similar")
def get_similar_players(player_name: str, n: int = Query(10, ge=1, le=50)):
    """
    En benzer n oyuncu — çok boyutlu benzerlik skoru.
    Vektör: core noun skorları (ağırlık 1.0) + modifier skorları (ağırlık 0.4).
    Cosine similarity sadece core noun'larla çalışıyordu;
    modifier'lar eklenerek "Pressure Engine" ile "Volume Engine" ayrışıyor.
    """
    _auto_invalidate()
    df = _load_scores()

    # Sorgu oyuncusunu bul
    match = _match_player(df, player_name)
    if match.empty:
        raise HTTPException(status_code=404, detail=f"{player_name} not found")

    # Vektör: core (ağırlık 1.0) + modifier (ağırlık 0.4)
    core_cols = [f"score_{c}" for c in CORE_NOUNS    if f"score_{c}" in df.columns]
    mod_cols  = [f"score_{c}" for c in MODIFIER_TAGS if f"score_{c}" in df.columns]

    core_mat = df[core_cols].fillna(0).values.astype(float)
    mod_mat  = df[mod_cols].fillna(0).values.astype(float) * 0.4 if mod_cols else np.zeros((len(df), 0))

    mat = np.hstack([core_mat, mod_mat]) if mod_cols else core_mat

    # L2 normalize
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    mat_norm = mat / norms

    # df'deki integer index yerine iloc pozisyonunu kullan
    iloc_idx = df.index.get_loc(match.index[0])
    query_vec = mat_norm[iloc_idx]
    similarities = mat_norm @ query_vec

    # Kendisini hariç tut, en yüksek n'yi al
    similarities[iloc_idx] = -1.0
    top_idx = np.argsort(similarities)[::-1][:n]

    results = []
    for i in top_idx:
        row = df.iloc[i]
        results.append({
            "name":         row["PLAYER_NAME"],
            "team":         row.get("TEAM_ABBREVIATION", ""),
            "position":     row.get("POSITION", ""),
            "primary_arch": row.get("primary_arch", ""),
            "overall_score": round(float(row["overall_score"]), 3) if pd.notna(row.get("overall_score")) else None,
            "overall_tier": row.get("overall_tier", ""),
            "similarity":   round(float(similarities[i]), 3),
        })
    return {"query": match.iloc[0]["PLAYER_NAME"], "similar": results}


@app.get("/api/player/career")
def get_player_career(name: str = Query(..., description="Oyuncu adı")):
    """
    Sezon bazında kariyer zaman çizelgesi.
    BREF_SLUG ile çapraz sezon eşleştirme; yoksa isim benzeri eşleşme.
    Döner: season, primary_arch, overall_score, GP listesi.
    """
    _auto_invalidate()
    hist = _load_historical()
    if hist.empty:
        raise HTTPException(status_code=503, detail="historical__labeled.parquet yok")

    # Önce tam isim eşleştirme (aksan/harf duyarsız)
    match = _match_player(hist, name)
    if match.empty:
        raise HTTPException(status_code=404, detail=f"{name} not found in career data")

    player_name_canonical = match.iloc[0]["PLAYER_NAME"]

    # BREF_SLUG varsa slug ile de eşleştir (isim değişmiş olabilir)
    slug = None
    slug_conflict = None
    if "BREF_SLUG" in match.columns:
        slugs = match["BREF_SLUG"].dropna().unique()
        if len(slugs) > 0:
            slug = slugs[0]
            slug_rows = hist[hist["BREF_SLUG"] == slug]
            if len(slug_rows) > len(match):
                match = slug_rows
            # Çakışma kontrolü: slug → birden fazla farklı oyuncu adı
            names_for_slug = slug_rows["PLAYER_NAME"].unique().tolist() if not slug_rows.empty else []
            if len(names_for_slug) > 1:
                slug_conflict = names_for_slug
                import logging
                logging.getLogger("uvicorn").warning(
                    "BREF_SLUG cakisma: slug=%s → %s", slug, names_for_slug
                )

    seasons = match.sort_values("SEASON")
    timeline = []
    for _, row in seasons.iterrows():
        ovr = row.get("overall_score")
        entry = {
            "season":       row["SEASON"],
            "team":         row.get("TEAM_ABBREVIATION", ""),
            "primary_arch": row.get("primary_arch", "") if isinstance(row.get("primary_arch"), str) else "",
            "overall_score": round(float(ovr), 3) if ovr is not None and pd.notna(ovr) else None,
            "gp":           int(row["GP"]) if pd.notna(row.get("GP")) else None,
            "pts":          round(float(row["PTS"]), 1) if pd.notna(row.get("PTS")) else None,
            "reb":          round(float(row["REB"]), 1) if pd.notna(row.get("REB")) else None,
            "ast":          round(float(row["AST"]), 1) if pd.notna(row.get("AST")) else None,
        }
        timeline.append(entry)

    # Son üç sezon maç başı (UI v3 B7): canlı sezon tarihsel tabloda yok, skor tablosundan eklenir
    from . import player_profile as pp
    cur = _match_player(_load_scores(), player_name_canonical)
    recent = pp.recent_seasons(hist, match, cur.iloc[0] if not cur.empty else None,
                               season_data.current_season(),
                               scored=_scored_season_rows(player_name_canonical, match))
    return {
        "name":          player_name_canonical,
        "slug":          slug,
        "slug_conflict": slug_conflict,
        "seasons":       timeline,
        "recent_seasons": recent,
    }


@app.get("/api/explore/pca")
def get_pca_loadings():
    """
    PCA yüklemeleri — PC1 ve PC2 için hangi arketip boyutunun ne kadar katkıda bulunduğunu döner.
    İstemci tarafı PCA ile tutarlı: 12 core noun skor vektörü üzerinden covariance PCA.
    """
    _auto_invalidate()
    df = _load_scores()
    score_cols = [f"score_{c}" for c in CORE_NOUNS if f"score_{c}" in df.columns]
    if len(score_cols) < 3:
        raise HTTPException(503, "Yeterli skor kolonu yok")

    mat = df[score_cols].fillna(0).values.astype(float)
    # Merkezi hale getir
    mat -= mat.mean(axis=0, keepdims=True)
    # Covariance
    cov = (mat.T @ mat) / max(len(mat) - 1, 1)

    # Power iteration ile PC1 ve PC2
    def power_iter(cov_m, deflate=None, iters=80):
        v = np.zeros(cov_m.shape[0])
        v[0] = 1.0
        if deflate is not None:
            for ev in deflate:
                v -= np.dot(ev, v) * ev
        for _ in range(iters):
            v = cov_m @ v
            if deflate is not None:
                for ev in deflate:
                    v -= np.dot(ev, v) * ev
            norm = np.linalg.norm(v)
            if norm < 1e-12:
                break
            v = v / norm
        return v

    ev1 = power_iter(cov)
    ev2 = power_iter(cov, deflate=[ev1])

    # Açıklanan varyans tahmini
    lam1 = float(ev1 @ cov @ ev1)
    lam2 = float(ev2 @ cov @ ev2)
    total_var = float(np.trace(cov))
    pct1 = round(lam1 / total_var, 4) if total_var > 0 else 0
    pct2 = round(lam2 / total_var, 4) if total_var > 0 else 0

    labels = [c.replace("score_", "") for c in score_cols]
    return {
        "pc1": {"pct_variance": pct1,
                "loadings": {l: round(float(ev1[i]), 4) for i, l in enumerate(labels)}},
        "pc2": {"pct_variance": pct2,
                "loadings": {l: round(float(ev2[i]), 4) for i, l in enumerate(labels)}},
    }


# ─── Auth + User + Article + Comment endpoints ────────────────────────────────

from .db   import init_db, get_conn
from . import moderation_words
from .auth import (hash_password, verify_password, create_token,
                   get_current_user, get_optional_user, require_admin,
                   burn_password_check)
from pydantic import BaseModel, EmailStr, Field
import re as _re

init_db()
try:
    from .rankit import seed_rankit as _seed_rankit
    _seed_rankit()
except Exception as _e:
    print(f"[startup] RankIt seed failed: {_e}", flush=True)

# Logo sağlayıcı çağrıları health-check'i geciktirmesin; mevcut canlı takımları
# deploy sonrasında arka planda ve idempotent biçimde tamamla.
def _rankit_logo_backfill_worker():
    try:
        from .rankit import backfill_rankit_team_logos
        _result = backfill_rankit_team_logos()
        print(f"[startup] RankIt logo backfill: {_result}", flush=True)
    except Exception as _e:
        print(f"[startup] RankIt logo backfill failed: {_e}", flush=True)

import threading as _threading
from .rankit_live_sync import background_jobs_enabled as _rankit_jobs_on
if _rankit_jobs_on():
    _threading.Thread(target=_rankit_logo_backfill_worker, daemon=True).start()

try:
    from .rankit_live_sync import start_rankit_live_sync as _start_rankit_live_sync
    _start_rankit_live_sync()
except Exception as _e:
    print(f"[startup] RankIt live sync failed to start: {_e}", flush=True)

try:
    from .fantasy_draft import start_fantasy_world as _start_fantasy_world
    _start_fantasy_world()
except Exception as _e:
    print(f"[startup] Fantasy world failed to start: {_e}", flush=True)

try:
    from .fantasy_live import start_fantasy_live as _start_fantasy_live
    _start_fantasy_live()
except Exception as _e:
    print(f"[startup] Fantasy live update failed to start: {_e}", flush=True)

try:
    from .rankit_catalog_sync import start_rankit_catalog_sync as _start_rankit_catalog_sync
    _start_rankit_catalog_sync()
except Exception as _e:
    print(f"[startup] RankIt catalog sync failed to start: {_e}", flush=True)

try:
    from .nba_season_sync import start_nba_season_sync as _start_nba_season_sync
    _start_nba_season_sync()
except Exception as _e:
    print(f"[startup] NBA season sync failed to start: {_e}", flush=True)

# Faz 4 sonrası tek-seferlik otomatik migration'lar — deploy'da HER başlangıçta
# çalışır, admin'in elle bir endpoint çağırmasına gerek YOK (ikisi de idempotent,
# ikinci/üçüncü deploy'da no-op olur). Startup'ı asla bloklamasınlar diye try/except.
try:
    _bf = _backfill_roster_json_once()
    print(f"[startup] roster_json backfill: {_bf}", flush=True)
except Exception as _e:
    print(f"[startup] roster_json backfill failed: {_e}", flush=True)
try:
    from .game_ws import sweep_stale_rooms_at_startup as _sweep_stale_rooms
    _n_swept = _sweep_stale_rooms()
    print(f"[startup] stale room sweep: {_n_swept} room(s) marked abandoned", flush=True)
except Exception as _e:
    print(f"[startup] stale room sweep failed: {_e}", flush=True)
try:
    from .football_ws import sweep_stale_football_rooms as _sweep_football_rooms
    _n_fb = _sweep_football_rooms()
    print(f"[startup] football room sweep: {_n_fb} room(s) marked abandoned", flush=True)
except Exception as _e:
    print(f"[startup] football room sweep failed: {_e}", flush=True)

# Teşhis: app.db gerçekte nereye yazıyor + kaç satır var? Volume kalıcılığını
# loglardan doğrulamak için. Restart sonrası sayılar 0'a düşüyorsa persistence bozuk.
# /data/... → volume (kalıcı) ; /app/data/... → image (restart'ta sıfırlanır)
import api.db as _dbmod
try:
    with get_conn() as _c:
        _u = _c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        _g = _c.execute("SELECT COUNT(*) FROM lineup_games").fetchone()[0]
    print(f"[startup] DB_PATH = {_dbmod.DB_PATH.resolve()}  users={_u}  lineup_games={_g}",
          flush=True)
except Exception as _e:
    print(f"[startup] DB_PATH diag failed: {_e}", flush=True)

# Teşhis: canlı skorlama yollarının (_load_scores, _load_affinity, lineup/duo/
# prospect/comparables endpoint'leri) okuduğu kritik data/*.parquet dosyaları
# gerçekten var mı + kaç satır? Deploy'da eksik bir dosya artık sessizce None/
# boş DataFrame dönmek yerine startup logunda görünür oluyor (bkz. FG3_PCT
# bug'ı — data/2025-26__player_Base.parquet .gitignore allowlist'inde yoktu,
# Railway'de hiç yoktu, hata da vermiyordu).
_CRITICAL_DATA_FILES = [
    "2025-26__player_scores.parquet",
    "historical__labeled.parquet",
    "2025-26__lineups_5man.parquet",
    "2025-26__lineups_2man.parquet",
    "2025-26__playoff_lineups_5man.parquet",
    "2025-26__playoff_lineups_2man.parquet",
    "2025-26__duo_compat.parquet",
    "2025-26__affinity_matrix.parquet",
    "2025-26__affinity_matrix_flex.parquet",
    "2025-26__versatility.parquet",
    "2025-26__team_standings.parquet",
    "2025-26__merged_bref.parquet",
    "2025-26__labeled.parquet",
    "position_lookup.parquet",
    "gleague__2025-26__player_scores.parquet",
    "euroleague__2025-26__player_scores.parquet",
    "ncaa__2025-26__player_scores.parquet",
]
_missing = []
for _fname in _CRITICAL_DATA_FILES:
    _fp = DATA / _fname
    if not _fp.exists():
        _missing.append(_fname)
        print(f"[startup] EKSİK kritik data dosyası: {_fname}", flush=True)
    else:
        try:
            # metadata.num_rows: satır grubu verisini hiç açmadan satır sayısını
            # okur (pd.read_parquet(..., columns=[]) YANLIŞ sonuç veriyor — 0
            # kolonla okunduğunda pandas satır sayısını da 0'a düşürüyor).
            import pyarrow.parquet as _pq
            _nrows = _pq.ParquetFile(_fp).metadata.num_rows
        except Exception:
            _nrows = "?"
        print(f"[startup] data ok: {_fname}  rows={_nrows}", flush=True)
if _missing:
    print(f"[startup] UYARI: {len(_missing)} kritik data dosyası eksik — "
          f".gitignore allowlist'ini ve deploy image'ını kontrol et: {_missing}",
          flush=True)

# ── Pydantic modelleri ────────────────────────────────────────────────────────

class RegisterBody(BaseModel):
    # admin_invite_code kaldırıldı (2026-09 güvenlik): admin yalnız sunucuda
    # src/make_admin.py ile atanır. Eski istemci alanı gönderirse yok sayılır.
    email: str
    username: str
    password: str
    # Kayıt formundaki zorunlu onay kutusu (Terms + Community Guidelines).
    # None: onay kutusundan önceki önbellekli istemci — kayıt reddedilmez,
    # kabul kaydı da yazılmaz; bir sonraki girişte "Updated terms" bandı çıkar.
    accept_terms: Optional[bool] = None

class LoginBody(BaseModel):
    email: str
    password: str

class PatchUserBody(BaseModel):
    is_banned: int = None
    role: Optional[str] = None   # "user" | "admin" — davet kodunun yerine panelden atama

class ForgotBody(BaseModel):
    email: str

class ResetBody(BaseModel):
    token: str
    password: str

class GoogleAuthBody(BaseModel):
    credential: str

class MobileAuthExchangeBody(BaseModel):
    code: str
    verifier: Optional[str] = None   # PKCE; eski APK'lar göndermez

class MobileCodeBody(BaseModel):
    challenge: Optional[str] = None  # base64url(SHA-256(verifier)), 43 karakter

class DeleteAccountBody(BaseModel):
    password: str = ""   # şifreli hesap: şifre
    confirm: str = ""    # şifresiz (Google) hesap: kullanıcı adı

class ArticleBody(BaseModel):
    title: str
    slug: str = ""
    content: str = ""
    cover_image_url: str = ""
    status: str = "draft"

class CommentBody(BaseModel):
    content: str

class SavePlayerBody(BaseModel):
    player_name: str
    season: str = Field(default_factory=season_data.current_season)

class SaveLineupBody(BaseModel):
    players: list
    score: float = None
    grade: str = ""
    pct: float = None
    label: str = ""

class SaveRosterBody(BaseModel):
    name: str
    source_mode: str = "single"    # 'single' | 'same_screen' | 'with_a_friend'
    mode: str = "classic"          # basketbol: 'classic'|'salarycap' — futbol: diziliş
    sim_era: str = None
    roster: list                   # basketbol 9, futbol 18 satır (bkz. ROSTER_SIZE)
    overall_pct: float = None
    grade: str = None
    sport: str = "basketball"      # 'basketball' | 'football'

_VALID_SOURCE_MODES = {"single", "same_screen", "with_a_friend"}
_VALID_ROSTER_MODES = {"classic", "salarycap"}
# Futbol kadrosu 18 kişi (11 ilk + 7 yedek) ve `mode` diziliş kodu taşıyor
# ('4-3-3'). Uç nokta basketbolun 9/classic kuralını sabit kodladığı için
# futbolda Save HİÇ çalışmıyordu — istek 400 dönüyor, arayüz sadece
# "Could not save." yazıyordu. Kurallar artık spora göre.
_VALID_SPORTS = {"basketball", "football"}
ROSTER_SIZE = {"basketball": 9, "football": 18}
_FOOTBALL_SHAPES = {"4-3-3", "4-2-3-1", "4-4-2", "3-5-2", "3-4-2-1", "4-1-4-1", "5-3-2"}

# ── Yardımcı ─────────────────────────────────────────────────────────────────

# ── Makale HTML'i: yalnız editörün (Tiptap StarterKit + Image + Link) ürettiği
# etiketler. Blog sayfası içeriği ham HTML olarak basıyor ve oturum token'ı
# localStorage'da — içerikteki tek bir <img onerror> okuyan HERKESİN oturumunu
# çalardı. Kaydederken ve okurken temizlenir; istemci de DOMPurify'dan geçirir.
import nh3 as _nh3
_ARTICLE_TAGS = {"p", "br", "strong", "b", "em", "i", "u", "s", "del", "code", "pre",
                 "blockquote", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
                 "hr", "a", "img", "span"}
_ARTICLE_ATTRS = {"a": {"href", "title", "target"}, "img": {"src", "alt", "title"},
                  "ol": {"start"}, "code": {"class"}, "pre": {"class"}}


def _clean_article_html(html: str) -> str:
    return _nh3.clean(html or "", tags=_ARTICLE_TAGS, attributes=_ARTICLE_ATTRS,
                      url_schemes={"http", "https", "mailto"},
                      link_rel="noopener noreferrer nofollow")


def _slugify(text: str) -> str:
    s = text.lower().strip()
    s = _re.sub(r"[^\w\s-]", "", s)
    s = _re.sub(r"[\s_-]+", "-", s)
    return s[:80]

def _row(r) -> dict:
    return dict(r) if r else None

# ── Auth ──────────────────────────────────────────────────────────────────────

# ── Giriş uçlarına özel sınırlar (2026-09 güvenlik) ──────────────────────────
# Genel IP sınırı tek başına yetmez: saldırgan binlerce IP'den TEK bir hesaba
# şifre deneyebilir. Bu sayaçlar HESABA (e-postaya) bağlı, IP'den bağımsız.
_AUTH_HITS: dict = {}
_AUTH_LOCK = threading.Lock()
LOGIN_FAIL_LIMIT, LOGIN_FAIL_WINDOW = 10, 15 * 60   # 15 dk'da 10 hatalı deneme
FORGOT_LIMIT, FORGOT_WINDOW = 3, 60 * 60            # saatte 3 sıfırlama e-postası


def _auth_hits(key: str, window: int, *, add: bool) -> int:
    now = time.time()
    with _AUTH_LOCK:
        hits = [t for t in _AUTH_HITS.get(key, ()) if now - t < window]
        if add:
            hits.append(now)
        if hits:
            _AUTH_HITS[key] = hits
        else:
            _AUTH_HITS.pop(key, None)
        if len(_AUTH_HITS) > 50_000:   # bellek tavanı: bayat anahtarları at
            for k in [k for k, v in _AUTH_HITS.items() if now - v[-1] > 3600]:
                _AUTH_HITS.pop(k, None)
        return len(hits)


def _auth_reset(key: str) -> None:
    with _AUTH_LOCK:
        _AUTH_HITS.pop(key, None)


def _reset_hash(token: str) -> str:
    """Sıfırlama token'ı DB'de yalnız özetiyle durur (mobil kodlar gibi)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# Yeni belirlenen şifreler 6–18 karakter (sahibin kararı, 2026-09-26). Yalnız
# kayıt ve sıfırlamada uygulanır; GİRİŞTE uzunluk bakılmaz, eski hesaplar
# eski şifreleriyle girmeye devam eder. frontend/src/lib/passwordRules.js ile aynı.
PASSWORD_MIN, PASSWORD_MAX = 6, 18
# Kullanım şartları + Community Guidelines sürümü (UGC / sıfır tolerans maddesi,
# docs/RANKIT_STORE_BLOCKERS_PLAN.md B7). Metin değişince tarih ilerler; eski
# sürümü kabul etmiş kullanıcılara sitede "Updated terms" bandı çıkar.
TERMS_VERSION = "2026-09-26"


def _check_new_password(password: str) -> None:
    if not PASSWORD_MIN <= len(password or "") <= PASSWORD_MAX:
        raise HTTPException(400, f"Password must be {PASSWORD_MIN}–{PASSWORD_MAX} characters")


@app.post("/api/auth/register")
def register(body: RegisterBody):
    # Rol her zaman "user": admin davet kodu kaldırıldı (internetten kaba
    # kuvvetle denenebiliyordu). Admin yalnız sunucuda src/make_admin.py ile.
    role = "user"
    if not body.email or "@" not in body.email:
        raise HTTPException(400, "Invalid email address")
    _check_new_password(body.password)
    if len(body.username) < 2:
        raise HTTPException(400, "Username must be at least 2 characters")
    if body.accept_terms is False:
        raise HTTPException(400, "Agree to the Terms of Service and Community Guidelines to continue")
    # Kullanıcı adı herkese görünen içerik: küfür/hakaret filtresi (B4).
    if moderation_words.blocked_word(body.username):
        raise HTTPException(400, "Choose a different username")
    hashed = hash_password(body.password)
    try:
        with get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO users (email, username, hashed_password, role, terms_version, terms_accepted_at)"
                " VALUES (?,?,?,?,?, CASE WHEN ? THEN datetime('now') END)",
                (body.email.lower(), body.username, hashed, role,
                 TERMS_VERSION if body.accept_terms else None, 1 if body.accept_terms else 0)
            )
            user_id = cur.lastrowid
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(409, "Email or username already taken")
        # DB hata metni istemciye gitmesin (tablo/kolon adı sızdırıyordu)
        logging.error("register failed: %s", e)
        raise HTTPException(500, "Could not create the account. Try again in a moment.")
    token = create_token(user_id, role)
    return {"token": token, "user": {"id": user_id, "email": body.email, "username": body.username, "role": role}}

@app.post("/api/auth/login")
def login(body: LoginBody):
    email = body.email.lower()
    fail_key = f"login:{email}"
    if _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=False) >= LOGIN_FAIL_LIMIT:
        raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.",
                            headers={"Retry-After": str(LOGIN_FAIL_WINDOW)})
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not row or not row["hashed_password"]:
        burn_password_check(body.password)   # hesap yokken de aynı süre
        _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=True)
        raise HTTPException(401, "Incorrect email or password")
    if not verify_password(body.password, row["hashed_password"]):
        _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=True)
        raise HTTPException(401, "Incorrect email or password")
    if row["is_banned"]:
        raise HTTPException(403, "This account has been suspended")
    _auth_reset(fail_key)
    token = create_token(row["id"], row["role"])
    return {"token": token, "user": {"id": row["id"], "email": row["email"],
                                      "username": row["username"], "role": row["role"]}}

def _google_identity(credential: str) -> dict:
    """Google kimlik belgesini doğrular (hedef kitle, issuer, doğrulanmış e-posta) ve tokeninfo'yu döner. Giriş ve bağlama aynı kapıdan geçer."""
    # Hedef kitle kontrolü ZORUNLU: GOOGLE_CLIENT_ID yokken başka herhangi bir
    # uygulama için üretilmiş bir Google token'ı da kabul ediliyordu.
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in is not available right now")
    if not credential or len(credential) > 4096:
        raise HTTPException(400, "Invalid Google token")
    try:
        resp = httpx.get("https://oauth2.googleapis.com/tokeninfo",
                         params={"id_token": credential}, timeout=10)
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach Google — try again")
    if resp.status_code != 200:
        raise HTTPException(400, "Invalid Google token")
    info = resp.json()
    if info.get("aud") != GOOGLE_CLIENT_ID:
        raise HTTPException(400, "Token audience mismatch")
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(400, "Invalid Google token")
    if str(info.get("email_verified", "")).lower() != "true":
        raise HTTPException(400, "Your Google email address is not verified")
    if not info.get("email", ""):
        raise HTTPException(400, "No email in Google token")
    return info


@app.post("/api/auth/google")
def google_auth(body: GoogleAuthBody):
    info = _google_identity(body.credential)
    email = info.get("email", "")
    base = _re.sub(r"[^A-Za-z0-9_]", "", info.get("given_name", email.split("@")[0]))[:20] or "user"
    if moderation_words.blocked_word(base):
        base = "member"
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email.lower(),)).fetchone()
        if row:
            if row["is_banned"]:
                raise HTTPException(403, "Account suspended")
            if row["google_blocked"]:
                # Kullanıcı Ayarlar'dan Google bağlantısını kendisi kesti: e-posta eşleşse bile Google ile girilmez.
                raise HTTPException(403, "Google sign-in is turned off for this account. Sign in with your password.")
            user_id, role = row["id"], row["role"]
            if row["hashed_password"] and not row["email_verified"]:
                # Önden ele geçirme: biri bu e-postayla şifreli bir hesap açmış
                # ama e-postanın sahibi olduğunu hiç kanıtlamamış olabilir.
                # E-postanın gerçek sahibi (Google) gelince o şifre ve açık
                # oturumlar düşer; şifre gerekirse sıfırlama e-postasıyla alınır.
                conn.execute("""UPDATE users SET hashed_password='', email_verified=1,
                                token_version=token_version+1 WHERE id=?""", (user_id,))
            elif not row["email_verified"]:
                conn.execute("UPDATE users SET email_verified=1 WHERE id=?", (user_id,))
            conn.execute("UPDATE users SET google_linked=1 WHERE id=?", (user_id,))
        else:
            username = base
            for i in range(1, 100):
                exists = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
                if not exists:
                    break
                username = f"{base}{i}"
            # Google düğmesinin altındaki "By continuing you agree…" satırı kabul sayılır.
            cur = conn.execute(
                "INSERT INTO users (email, username, hashed_password, role, email_verified, terms_version, terms_accepted_at, google_linked)"
                " VALUES (?,?,?,?,1,?,datetime('now'),1)",
                (email.lower(), username, "", "user", TERMS_VERSION),
            )
            user_id, role = cur.lastrowid, "user"
        user_row = conn.execute(
            "SELECT id,email,username,role FROM users WHERE id=?", (user_id,)
        ).fetchone()
    return {"token": create_token(user_id, role), "user": dict(user_row)}

@app.post("/api/auth/forgot-password")
def forgot_password(body: ForgotBody):
    email = body.email.lower()
    # E-posta başına sınır: birine sıfırlama e-postası yağdırılamasın (Brevo
    # kotası + gönderen itibarı). Cevap yine aynı: hesabın varlığı sızmasın.
    if _auth_hits(f"forgot:{email}", FORGOT_WINDOW, add=True) > FORGOT_LIMIT:
        return {"ok": True}
    with get_conn() as conn:
        row = conn.execute("SELECT id, email FROM users WHERE email=?", (email,)).fetchone()
    if row:
        token = secrets.token_urlsafe(32)
        # Süre SQLite'ın datetime('now') biçiminde: isoformat() "T" ayraçlı
        # yazıyordu, metin karşılaştırmasında "T" > " " olduğu için bağlantı
        # 1 saat yerine UTC gün sonuna kadar geçerli kalıyordu.
        expires = (datetime.utcnow() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        with get_conn() as conn:
            conn.execute("UPDATE users SET reset_token=?, reset_expires=? WHERE id=?",
                         (_reset_hash(token), expires, row["id"]))
        reset_url = f"{SITE_URL}/reset-password?token={token}"
        _send_email(
            row["email"],
            "Primary Arch — Password Reset",
            f"""<p>Click the link below to reset your password. It expires in 1 hour.</p>
            <p><a href="{reset_url}">{reset_url}</a></p>
            <p>If you didn't request this, you can ignore this email.</p>""",
        )
    return {"ok": True}  # always OK — don't reveal if email exists

@app.post("/api/auth/reset-password")
def reset_password(body: ResetBody):
    _check_new_password(body.password)
    if not body.token or len(body.token) > 200:
        raise HTTPException(400, "Invalid or expired reset link")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, role FROM users WHERE reset_token=? AND reset_expires > datetime('now')",
            (_reset_hash(body.token),),
        ).fetchone()
    if not row:
        raise HTTPException(400, "Invalid or expired reset link")
    hashed = hash_password(body.password)
    with get_conn() as conn:
        # token_version+1: şifre değişti, o ana kadarki TÜM oturumlar düşer.
        # Bağlantıyı açabilen e-postanın sahibidir → email_verified.
        conn.execute(
            """UPDATE users SET hashed_password=?, reset_token=NULL, reset_expires=NULL,
                   token_version=token_version+1, email_verified=1 WHERE id=?""",
            (hashed, row["id"]),
        )
        user_row = conn.execute("SELECT id,email,username,role FROM users WHERE id=?", (row["id"],)).fetchone()
    _auth_reset(f"login:{user_row['email'].lower()}")
    new_token = create_token(row["id"], row["role"])
    return {"token": new_token, "user": dict(user_row)}

# /api/auth/promote KALDIRILDI (2026-09 güvenlik): davet kodu internetten
# sınırsız denenebiliyordu. Admin yalnız sunucuda: python src/make_admin.py

@app.post("/api/csp-report", status_code=204, include_in_schema=False)
async def csp_report(request: Request):
    """Tarayıcının CSP ihlal raporları (Report-Only). Loga özet düşer; saatte
    en çok 300 satır — kötü niyetli rapor yağmuru logu boğmasın."""
    body = (await request.body())[:8192]
    if _auth_hits("csp-report", 3600, add=True) <= 300:
        try:
            rep = json.loads(body or b"{}").get("csp-report", {})
            logging.warning("CSP report: %s blocked %s on %s",
                            str(rep.get("violated-directive", ""))[:80],
                            str(rep.get("blocked-uri", ""))[:200],
                            str(rep.get("document-uri", ""))[:200])
        except Exception:
            pass
    return Response(status_code=204)


@app.post("/api/admin/cloudinary/sign", include_in_schema=False)
def admin_cloudinary_sign(_user=Depends(require_admin)):
    """Makale görseli için tek yüklemelik Cloudinary imzası (yalnız admin).

    Eskiden editör imzasız bir upload preset'iyle yüklüyordu; preset adı
    herkese açık pakette olduğu için herkes hesaba dosya yükleyebiliyordu.
    Gizli anahtar sunucuda kalır, tarayıcı yalnız bu imzayı görür. Sunucuda
    anahtar tanımlı değilse 503: editör geçiş döneminde eski yola düşer.
    İmza: parametreler alfabetik, "a=1&b=2" + api_secret, SHA-1 (Cloudinary)."""
    cloud = os.environ.get("CLOUDINARY_CLOUD_NAME") or os.environ.get("VITE_CLOUDINARY_CLOUD_NAME")
    key, secret = os.environ.get("CLOUDINARY_API_KEY"), os.environ.get("CLOUDINARY_API_SECRET")
    if not (cloud and key and secret):
        raise HTTPException(503, "Signed uploads are not configured")
    params = {"folder": "articles", "timestamp": str(int(time.time()))}
    to_sign = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    signature = hashlib.sha1((to_sign + secret).encode("utf-8")).hexdigest()
    return {"cloud_name": cloud, "api_key": key, "signature": signature, **params}


@app.get("/api/admin/request-ip", include_in_schema=False)
def admin_request_ip(request: Request, _user=Depends(require_admin)):
    """Canlıda istek sınırının doğru IP'yi gördüğünü doğrulamak için."""
    h = request.headers
    return {"resolved": client_ip(request),
            "x_forwarded_for": h.get("x-forwarded-for"),
            "x_real_ip": h.get("x-real-ip"),
            "cf_connecting_ip": h.get("cf-connecting-ip"),
            "client_host": request.client.host if request.client else None}

def _has_password(hashed) -> bool:
    return hashed not in ("", "!", None)


def _account_payload(conn, uid: int) -> dict:
    """/api/auth/me ve hesap uçlarının ortak yanıtı (eklemeli: eski alanlar aynen duruyor)."""
    row = conn.execute("""SELECT id,email,username,role,created_at,hashed_password,terms_version,terms_accepted_at,
                                 pending_email,google_linked
                          FROM users WHERE id=?""", (uid,)).fetchone()
    if not row:
        raise HTTPException(404, "User not found")
    out = _row(row)
    # Hesap silme formu neyi soracağını bilsin: şifre mi, kullanıcı adı mı.
    out["has_password"] = _has_password(out.pop("hashed_password", ""))
    # Güncel şartlar kabul edilmediyse site engellemeyen bir bant gösterir.
    out["terms_current"] = out.pop("terms_version", None) == TERMS_VERSION
    out["google_linked"] = bool(out["google_linked"])
    # Basketbol + futbol kayıtlı kadroları birlikte (mobil çekmece profil kartı)
    out["saved_roster_count"] = conn.execute("SELECT COUNT(*) FROM saved_rosters WHERE user_id=?", (uid,)).fetchone()[0]
    return out


@app.get("/api/auth/me")
def me(user=Depends(get_current_user)):
    with get_conn() as conn:
        return _account_payload(conn, int(user["sub"]))


@app.post("/api/account/accept-terms")
def accept_terms(user=Depends(get_current_user)):
    """"Updated terms" bandındaki onay: güncel sürüm ve kabul zamanı hesaba yazılır."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET terms_version=?, terms_accepted_at=datetime('now') WHERE id=?",
                     (TERMS_VERSION, int(user["sub"])))
    return {"ok": True, "terms_current": True}


# ── Hesap ayarları (UI v3: Settings sayfası) ─────────────────────────────────
USERNAME_RX = _re.compile(r"^[A-Za-z0-9_]{3,24}$")
EMAIL_RX = _re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_CHANGE_TTL_H = 24
EXPORT_COOLDOWN_H = 24
ACCOUNT_EDIT_LIMIT, ACCOUNT_EDIT_WINDOW = 20, 60 * 60        # saatte en çok 20 profil düzenlemesi
EMAIL_CHANGE_LIMIT = 5                                       # saatte en çok 5 e-posta değişikliği isteği


class PatchAccountBody(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str


class ConfirmEmailBody(BaseModel):
    token: str


class LinkGoogleBody(BaseModel):
    credential: str


@app.patch("/api/account")
def patch_account(body: PatchAccountBody, user=Depends(get_current_user)):
    """Kullanıcı adı hemen değişir; e-posta YENİ adrese gönderilen onay bağlantısıyla (POST /api/account/confirm-email) geçer —
    o zamana kadar `pending_email` döner ve eski e-posta geçerli kalır."""
    uid = int(user["sub"])
    if body.username is None and body.email is None:
        raise HTTPException(400, "Nothing to update")
    if _auth_hits(f"acct:{uid}", ACCOUNT_EDIT_WINDOW, add=True) > ACCOUNT_EDIT_LIMIT:
        raise HTTPException(429, "Too many changes. Try again later.", headers={"Retry-After": str(ACCOUNT_EDIT_WINDOW)})
    mail_to_send = None
    with get_conn() as conn:
        row = conn.execute("SELECT id,email,username FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        if body.username is not None:
            name = body.username.strip()
            if not USERNAME_RX.match(name):
                raise HTTPException(400, "Username must be 3–24 characters: letters, numbers and underscores")
            if moderation_words.blocked_word(name):
                raise HTTPException(400, "Choose a different username")
            taken = conn.execute("SELECT id FROM users WHERE lower(username)=lower(?) AND id!=?", (name, uid)).fetchone()
            if taken:
                raise HTTPException(409, "That username is taken")
            if name != row["username"]:
                try:
                    conn.execute("UPDATE users SET username=? WHERE id=?", (name, uid))
                except Exception as e:                       # UNIQUE (büyük/küçük harf duyarlı kısıt) yarışı
                    if "UNIQUE" in str(e):
                        raise HTTPException(409, "That username is taken")
                    raise
        if body.email is not None:
            new = body.email.strip().lower()
            if len(new) > 254 or not EMAIL_RX.match(new):
                raise HTTPException(400, "Invalid email address")
            if new == row["email"].lower():
                raise HTTPException(400, "That is already your email address")
            if conn.execute("SELECT id FROM users WHERE lower(email)=? AND id!=?", (new, uid)).fetchone():
                raise HTTPException(409, "That email address is already in use")
            if _auth_hits(f"email-change:{uid}", 3600, add=True) > EMAIL_CHANGE_LIMIT:
                raise HTTPException(429, "Too many email change requests. Try again later.", headers={"Retry-After": "3600"})
            token = secrets.token_urlsafe(32)
            expires = (datetime.utcnow() + timedelta(hours=EMAIL_CHANGE_TTL_H)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("UPDATE users SET pending_email=?, email_change_token=?, email_change_expires=? WHERE id=?",
                         (new, _reset_hash(token), expires, uid))
            mail_to_send = (new, row["email"], token)
        payload = _account_payload(conn, uid)
    if mail_to_send:
        new, old, token = mail_to_send
        url = f"{SITE_URL}/confirm-email?token={token}"
        _send_email(new, "Primary Arch — Confirm your new email",
                    f"""<p>Confirm this address to use it for your Primary Arch account. The link expires in {EMAIL_CHANGE_TTL_H} hours.</p>
                    <p><a href="{url}">{url}</a></p><p>If you did not ask for this, ignore this email.</p>""")
        _send_email(old, "Primary Arch — Email change requested",
                    f"""<p>Someone asked to change the email on your Primary Arch account to {new}.
                    Nothing changes until that address is confirmed. If this was not you, change your password.</p>""")
    return payload


@app.post("/api/account/confirm-email")
def confirm_email_change(body: ConfirmEmailBody):
    """Onay bağlantısındaki token (giriş gerekmez: bağlantıyı açan yeni posta kutusunun sahibidir)."""
    if not body.token or len(body.token) > 200:
        raise HTTPException(400, "Invalid or expired confirmation link")
    with get_conn() as conn:
        row = conn.execute("""SELECT id,pending_email FROM users WHERE email_change_token=? AND email_change_expires > datetime('now')
                              AND pending_email IS NOT NULL""", (_reset_hash(body.token),)).fetchone()
        if not row:
            raise HTTPException(400, "Invalid or expired confirmation link")
        if conn.execute("SELECT id FROM users WHERE lower(email)=? AND id!=?", (row["pending_email"], row["id"])).fetchone():
            raise HTTPException(409, "That email address is already in use")
        conn.execute("""UPDATE users SET email=?, email_verified=1, pending_email=NULL, email_change_token=NULL,
                        email_change_expires=NULL WHERE id=?""", (row["pending_email"], row["id"]))
    return {"ok": True, "email": row["pending_email"]}


@app.post("/api/account/change-password")
def change_password(body: ChangePasswordBody, user=Depends(get_current_user)):
    """Şifre değiştirir ve diğer tüm oturumları düşürür; yanıttaki yeni token bu oturumu sürdürür. Google'la açılmış (şifresiz)
    hesap 400 alır: şifreyi "Forgot password" bağlantısıyla belirler."""
    uid = int(user["sub"])
    with get_conn() as conn:
        row = conn.execute("SELECT id,email,role,hashed_password FROM users WHERE id=?", (uid,)).fetchone()
    if not row:
        raise HTTPException(404, "User not found")
    if not _has_password(row["hashed_password"]):
        raise HTTPException(400, "No password set — use the reset link to create one")
    fail_key = f"login:{row['email'].lower()}"                     # giriş sayacıyla ortak: ikinci bir kaba kuvvet kapısı olmasın
    if _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=False) >= LOGIN_FAIL_LIMIT:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.", headers={"Retry-After": str(LOGIN_FAIL_WINDOW)})
    if not verify_password(body.current_password, row["hashed_password"]):
        _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=True)
        raise HTTPException(400, "Your current password is incorrect")
    _check_new_password(body.new_password)
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password you are not using now")
    with get_conn() as conn:
        conn.execute("UPDATE users SET hashed_password=?, token_version=token_version+1 WHERE id=?",
                     (hash_password(body.new_password), uid))
    _auth_reset(fail_key)
    return {"ok": True, "token": create_token(uid, row["role"])}


@app.post("/api/account/google/unlink")
def unlink_google(user=Depends(get_current_user)):
    """Google ile girişi kapatır. Tek giriş yöntemi Google ise (şifre yok) 400; kullanıcı önce şifre belirlemeli."""
    uid = int(user["sub"])
    with get_conn() as conn:
        row = conn.execute("SELECT hashed_password, google_linked FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        if not row["google_linked"]:
            raise HTTPException(400, "Google is not connected to this account")
        if not _has_password(row["hashed_password"]):
            raise HTTPException(400, "Google is your only sign-in method. Set a password first (use the reset link).")
        conn.execute("UPDATE users SET google_linked=0, google_blocked=1 WHERE id=?", (uid,))
        return _account_payload(conn, uid)


@app.post("/api/account/google/link")
def link_google(body: LinkGoogleBody, user=Depends(get_current_user)):
    """Google ile girişi yeniden açar: Google hesabının e-postası bu hesabınkiyle aynı olmalı."""
    uid = int(user["sub"])
    info = _google_identity(body.credential)
    with get_conn() as conn:
        row = conn.execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        if info["email"].lower() != row["email"].lower():
            raise HTTPException(400, "That Google account uses a different email address")
        conn.execute("UPDATE users SET google_linked=1, google_blocked=0, email_verified=1 WHERE id=?", (uid,))
        return _account_payload(conn, uid)


def _parse_json(v):
    try:
        return json.loads(v) if isinstance(v, str) else v
    except Exception:
        return v


def _build_export(uid: int) -> dict:
    """Kullanıcının kendi verisi: profil, kayıtlı oyuncu / beşli / kadro, oyun sonuçları, RankIt günlüğü."""
    with get_conn() as conn:
        prof = conn.execute("SELECT id,email,username,role,created_at,terms_version,terms_accepted_at FROM users WHERE id=?", (uid,)).fetchone()
        q = lambda sql, lim: [dict(r) for r in conn.execute(sql + f" LIMIT {lim}", (uid,)).fetchall()]   # noqa: E731
        players = q("SELECT player_name, season, created_at FROM saved_players WHERE user_id=? ORDER BY id", 2000)
        lineups = q("SELECT players, score, grade, pct, label, created_at FROM saved_lineups WHERE user_id=? ORDER BY id", 1000)
        rosters = q("SELECT name, sport, mode, source_mode, sim_era, overall_pct, grade, roster_json, created_at FROM saved_rosters WHERE user_id=? ORDER BY id", 1000)
        games = q("SELECT mode, pct, grade, wins, season_result, sim_era, created_at FROM lineup_games WHERE user_id=? ORDER BY id", 5000)
        diary = q("""SELECT e.id, e.match_id, e.watched_date, e.rating, e.review, e.is_rewatch, e.visibility, e.classic, e.spoiler, e.created_at,
                            (SELECT group_concat(tag, ',') FROM rankit_entry_tags t WHERE t.entry_id=e.id) AS tags
                     FROM rankit_diary_entries e WHERE e.user_id=? ORDER BY e.id""", 20000)
    for r in lineups:
        r["players"] = _parse_json(r["players"])
    for r in rosters:
        r["roster_json"] = _parse_json(r["roster_json"])
    for r in diary:
        r["tags"] = [t for t in (r.pop("tags") or "").split(",") if t]
    return {"exported_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "profile": dict(prof) if prof else None,
            "saved_players": players, "saved_lineups": lineups, "saved_rosters": rosters, "game_results": games, "rankit_diary": diary}


def _email_export(uid: int, to: str) -> None:
    import base64
    data = _build_export(uid)
    raw = json.dumps(data, ensure_ascii=False, indent=1, default=str).encode("utf-8")
    counts = {k: len(v) for k, v in data.items() if isinstance(v, list)}
    summary = "".join(f"<li>{k.replace('_', ' ')}: {n}</li>" for k, n in counts.items())
    _send_email(to, "Primary Arch — Your data export",
                f"<p>Your data is attached as a JSON file.</p><ul>{summary}</ul><p>If you did not ask for this, change your password.</p>",
                attachments=[{"name": "primary-arch-export.json", "content": base64.b64encode(raw).decode("ascii")}])


@app.post("/api/account/export", status_code=202)
def request_data_export(background: BackgroundTasks, user=Depends(get_current_user)):
    """Verinin kopyasını hesabın e-postasına gönderir. 24 saatte bir (sayaç DB'de: yeniden başlatmada sıfırlanmaz)."""
    uid = int(user["sub"])
    with get_conn() as conn:
        row = conn.execute("SELECT email, last_export_at FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        claimed = conn.execute(
            f"UPDATE users SET last_export_at=datetime('now') WHERE id=? AND (last_export_at IS NULL OR last_export_at <= datetime('now','-{EXPORT_COOLDOWN_H} hours'))",
            (uid,)).rowcount
        if not claimed:
            wait = conn.execute(
                "SELECT CAST((julianday(last_export_at, ?) - julianday('now')) * 86400 AS INTEGER) FROM users WHERE id=?",
                (f"+{EXPORT_COOLDOWN_H} hours", uid)).fetchone()[0]
            raise HTTPException(429, "You can request one export every 24 hours.",
                                headers={"Retry-After": str(max(int(wait or 0), 60))})
    background.add_task(_email_export, uid, row["email"])
    return {"ok": True, "email": row["email"]}


_PKCE_RX = _re.compile(r"^[A-Za-z0-9_-]{43}$")


def _pkce_challenge(verifier: str) -> str:
    import base64
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


@app.post("/api/auth/mobile-code")
def create_mobile_auth_code(body: Optional[MobileCodeBody] = None, user=Depends(get_current_user)):
    """Canli web oturumunu APK'ya tek kullanimlik kodla devreder.

    JWT deep-link URL'sine yazilmaz; ham kod yalnizca bir kez ve 5 dakika
    boyunca kullanilabilir. Veritabaninda da kodun sadece SHA-256 ozeti tutulur.
    """
    uid = int(user["sub"])
    challenge = (body.challenge or "").strip() if body else ""
    if challenge and not _PKCE_RX.match(challenge):
        raise HTTPException(400, "Invalid app challenge — start sign-in from the app again")
    raw_code = secrets.token_urlsafe(32)
    code_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
    expires_at = (datetime.utcnow() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        conn.execute("DELETE FROM mobile_auth_codes WHERE expires_at < datetime('now') OR used_at IS NOT NULL")
        conn.execute(
            "INSERT INTO mobile_auth_codes(code_hash,user_id,expires_at,challenge) VALUES(?,?,?,?)",
            (code_hash, uid, expires_at, challenge or None),
        )
    return {"code": raw_code, "expires_in": 300, "deep_link": f"rankit://auth?code={raw_code}"}

@app.post("/api/auth/mobile-exchange")
def exchange_mobile_auth_code(body: MobileAuthExchangeBody):
    if not body.code or len(body.code) > 200:
        raise HTTPException(400, "Invalid mobile authorization code")
    code_hash = hashlib.sha256(body.code.encode("utf-8")).hexdigest()
    with get_conn() as conn:
        row = conn.execute("""SELECT c.id,c.user_id,c.challenge,u.email,u.username,u.role,u.is_banned
            FROM mobile_auth_codes c JOIN users u ON u.id=c.user_id
            WHERE c.code_hash=? AND c.used_at IS NULL AND c.expires_at >= datetime('now')""",
            (code_hash,),
        ).fetchone()
        if not row:
            raise HTTPException(401, "Mobile authorization code expired or already used")
        # Kod ÖNCE harcanır: yanlış doğrulayıcıyla bir deneme hakkı bile kalmaz.
        changed = conn.execute(
            "UPDATE mobile_auth_codes SET used_at=datetime('now') WHERE id=? AND used_at IS NULL",
            (row["id"],),
        ).rowcount
        if changed != 1:
            raise HTTPException(401, "Mobile authorization code already used")
    # PKCE: kod bir doğrulayıcı özetine bağlıysa, yalnız o doğrulayıcıyı
    # bilen (akışı başlatan uygulama) takas edebilir. Özetsiz kod = eski APK;
    # MOBILE_PKCE_REQUIRED=1 olunca onlar da reddedilir.
    if row["challenge"]:
        if not body.verifier or len(body.verifier) > 200 or not hmac.compare_digest(
                _pkce_challenge(body.verifier), row["challenge"]):
            raise HTTPException(401, "This sign-in was started on another device — try again from the app")
    elif os.environ.get("MOBILE_PKCE_REQUIRED") == "1":
        raise HTTPException(401, "Update RankIt to sign in")
    if row["is_banned"]:
        raise HTTPException(403, "This account has been suspended")
    account = {"id": row["user_id"], "email": row["email"], "username": row["username"], "role": row["role"]}
    return {"token": create_token(row["user_id"], row["role"]), "user": account}

# ── Articles (public) ─────────────────────────────────────────────────────────

@app.get("/api/articles")
def list_articles(limit: int = Query(20), offset: int = Query(0)):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT a.id, a.title, a.slug, a.cover_image_url, a.created_at, a.updated_at,
                      a.content, u.username as author
               FROM articles a LEFT JOIN users u ON a.author_id=u.id
               WHERE a.status='published'
               ORDER BY a.created_at DESC LIMIT ? OFFSET ?""",
            (limit, offset)
        ).fetchall()
    # Blog dizini (handoff 10b) özet + okuma süresi istiyor; şemada alan yok,
    # içerikten türetiliyor. Tam içerik liste yanıtına KONMUYOR.
    import re as _re, html as _html
    out = []
    for r in rows:
        d = _row(r)
        text = _html.unescape(_re.sub(r"<[^>]+>", " ", d.pop("content", "") or ""))
        text = _re.sub(r"\s+", " ", text).strip()
        words = len(text.split())
        d["excerpt"] = (text[:180].rsplit(" ", 1)[0] + "…") if len(text) > 180 else text
        d["read_minutes"] = max(1, round(words / 220)) if words else None
        out.append(d)
    return {"articles": out}

@app.get("/api/articles/{slug}")
def get_article(slug: str, user=Depends(get_optional_user)):
    with get_conn() as conn:
        row = conn.execute(
            """SELECT a.*, u.username as author
               FROM articles a LEFT JOIN users u ON a.author_id=u.id
               WHERE a.slug=?""", (slug,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Article not found")
    art = _row(row)
    art["content"] = _clean_article_html(art.get("content"))   # eski kayıtlar da temiz dönsün
    if art["status"] != "published":
        if not user or user.get("role") != "admin":
            raise HTTPException(404, "Article not found")
    return art

# ── Articles (admin) ──────────────────────────────────────────────────────────

@app.get("/api/admin/articles")
def admin_list_articles(user=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT a.id, a.title, a.slug, a.status, a.cover_image_url,
                      a.created_at, a.updated_at, u.username as author
               FROM articles a LEFT JOIN users u ON a.author_id=u.id
               ORDER BY a.created_at DESC"""
        ).fetchall()
    return {"articles": [_row(r) for r in rows]}

@app.post("/api/admin/articles")
def create_article(body: ArticleBody, user=Depends(require_admin)):
    slug = body.slug.strip() or _slugify(body.title)
    if not slug:
        raise HTTPException(400, "Title is required")
    from datetime import datetime as _dt
    now = _dt.utcnow().isoformat()
    try:
        with get_conn() as conn:
            cur = conn.execute(
                """INSERT INTO articles (title, slug, content, cover_image_url, author_id, status, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (body.title, slug, _clean_article_html(body.content), body.cover_image_url or None,
                 int(user["sub"]), body.status, now, now)
            )
            return {"id": cur.lastrowid, "slug": slug}
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(409, "This slug is already in use")
        logging.error("create_article failed: %s", e)
        raise HTTPException(500, "Could not save the article. Try again in a moment.")

@app.put("/api/admin/articles/{article_id}")
def update_article(article_id: int, body: ArticleBody, user=Depends(require_admin)):
    from datetime import datetime as _dt
    now = _dt.utcnow().isoformat()
    slug = body.slug.strip() or _slugify(body.title)
    with get_conn() as conn:
        conn.execute(
            """UPDATE articles SET title=?, slug=?, content=?, cover_image_url=?,
               status=?, updated_at=? WHERE id=?""",
            (body.title, slug, _clean_article_html(body.content), body.cover_image_url or None,
             body.status, now, article_id)
        )
    return {"ok": True, "slug": slug}

@app.get("/api/admin/users")
def admin_list_users(_user=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id,email,username,role,is_banned,created_at FROM users ORDER BY created_at DESC"
        ).fetchall()
    return {"users": [dict(r) for r in rows]}

@app.patch("/api/admin/users/{user_id}")
def admin_patch_user(user_id: int, body: PatchUserBody, _user=Depends(require_admin)):
    """Ban ve rol. Rolü yalnız zaten admin olan biri değiştirebilir (require_admin
    rolü DB'den okur); kendi yetkini kaldıramazsın, son admin düşürülemez —
    panel kimsesiz kalmasın. Her değişiklik denetim için loglanır."""
    actor = int(_user["sub"])
    with get_conn() as conn:
        target = conn.execute("SELECT id, role, username FROM users WHERE id=?", (user_id,)).fetchone()
        if not target:
            raise HTTPException(404, "User not found")
        if body.is_banned is not None:
            if user_id == actor and body.is_banned:
                raise HTTPException(400, "You can't ban your own account")
            conn.execute("UPDATE users SET is_banned=? WHERE id=?", (body.is_banned, user_id))
            logging.warning("ADMIN AUDIT: user %s set is_banned=%s on user %s", actor, body.is_banned, user_id)
        if body.role is not None and body.role != target["role"]:
            if body.role not in ("user", "admin"):
                raise HTTPException(400, "Role must be 'user' or 'admin'")
            if body.role == "user":
                if user_id == actor:
                    raise HTTPException(400, "You can't remove your own admin role")
                admins = conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND is_banned=0").fetchone()[0]
                if admins <= 1:
                    raise HTTPException(400, "At least one admin must remain")
            conn.execute("UPDATE users SET role=? WHERE id=?", (body.role, user_id))
            logging.warning("ADMIN AUDIT: user %s set role=%s on user %s (%s)",
                            actor, body.role, user_id, target["username"])
    return {"ok": True}

# /all must come BEFORE /{user_id} — otherwise FastAPI tries int("all") → 422
@app.delete("/api/admin/users/all")
def delete_all_users(_user=Depends(require_admin)):
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        conn.execute("DELETE FROM saved_lineups")
        conn.execute("DELETE FROM saved_players")
        conn.execute("DELETE FROM comments")
        conn.execute("DELETE FROM users")
    return {"deleted": count}

def _delete_account(conn, uid: int) -> None:
    """Kullanıcıyı ve ona ait her şeyi siler.

    37 bağlantı ON DELETE CASCADE / SET NULL ile kendiliğinden temizlenir.
    Silmeyi ENGELLEYEN dört bağlantı (kuralsız FK) ve iki kuralsız sütun
    önce boşaltılır; polimorfik takip/favori satırları (target_type='user')
    ayrıca silinir. Bunlar yokken kullanıcı silme FK hatasıyla 500 dönüyordu.
    Şemaya kullanıcıya bağlı yeni bir sütun eklenirse buraya da eklenmeli
    (tests/test_security_hardening.py bunu şemadan denetliyor)."""
    conn.execute("UPDATE articles SET author_id=NULL WHERE author_id=?", (uid,))
    for col in ("player1_user_id", "player2_user_id", "turn_user_id"):
        conn.execute(f"UPDATE game_rooms SET {col}=NULL WHERE {col}=?", (uid,))
    conn.execute("UPDATE game_room_picks SET user_id=NULL WHERE user_id=?", (uid,))
    conn.execute("UPDATE rankit_review_comments SET reply_to_user_id=NULL WHERE reply_to_user_id=?", (uid,))
    for table in ("rankit_follows", "rankit_favorites"):
        conn.execute(f"DELETE FROM {table} WHERE target_type='user' AND target_id=?", (uid,))
    conn.execute("DELETE FROM users WHERE id=?", (uid,))


@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id: int, _user=Depends(require_admin)):
    if user_id == int(_user["sub"]):
        raise HTTPException(400, "Delete your own account from your profile instead")
    with get_conn() as conn:
        _delete_account(conn, user_id)
    logging.warning("ADMIN AUDIT: user %s deleted user %s", _user["sub"], user_id)
    return {"ok": True}


@app.post("/api/account/delete")
def delete_own_account(body: DeleteAccountBody, user=Depends(get_current_user)):
    """Kullanıcı kendi hesabını ve verisini kalıcı olarak siler (Google Play ve
    KVKK/GDPR: uygulamadan ve web'den hesap silme). Açık kalmış bir oturumla
    başkası silemesin diye yeniden doğrulama ister: şifreli hesapta şifre,
    şifresiz (Google) hesapta kullanıcı adı. Yanlışta 403 — 401 değil: sitenin
    fetch sarmalayıcısı 401'de oturumu kapatıyor. Denemeler giriş sayacına
    yazılır (kaba kuvvet için ikinci bir kapı olmasın)."""
    uid = int(user["sub"])
    with get_conn() as conn:
        row = conn.execute("SELECT id,email,username,role,hashed_password FROM users WHERE id=?",
                           (uid,)).fetchone()
    if not row:
        raise HTTPException(404, "User not found")
    fail_key = f"login:{row['email'].lower()}"
    if _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=False) >= LOGIN_FAIL_LIMIT:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.",
                            headers={"Retry-After": str(LOGIN_FAIL_WINDOW)})
    if row["hashed_password"] not in ("", "!", None):
        ok, wrong = verify_password(body.password, row["hashed_password"]), "Password is incorrect"
    else:
        ok, wrong = body.confirm.strip().lower() == row["username"].lower(), "Type your username to confirm"
    if not ok:
        _auth_hits(fail_key, LOGIN_FAIL_WINDOW, add=True)
        raise HTTPException(403, wrong)
    with get_conn() as conn:
        if row["role"] == "admin":
            others = conn.execute("""SELECT COUNT(*) FROM users
                WHERE role='admin' AND is_banned=0 AND id!=?""", (uid,)).fetchone()[0]
            if not others:
                raise HTTPException(400, "You are the only admin — make someone else an admin first")
        _delete_account(conn, uid)
    logging.warning("ACCOUNT DELETED: user %s deleted their own account", uid)
    return {"ok": True}

# ── Leaderboard moderasyonu (2026-08) ───────────────────────────────────────
# Eski (roster_json'sız) lineup_games kayıtları Board Challenge'a hiç
# düşmüyordu — kullanıcı kararı: bu kayıtları tek tek görüp silebilecek ve
# gerekirse Classic/Salary Cap/ikisini birden sıfırlayabilecek bir admin
# arayüzü olsun (bkz. docs/online-architecture-review-and-roadmap.md).

@app.get("/api/admin/lineup-games")
def admin_list_lineup_games(_user=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT lg.id, lg.mode, lg.pct, lg.grade, lg.wins, lg.season_result,
                      lg.sim_era, lg.roster_json IS NOT NULL AS has_roster,
                      lg.created_at, u.username
               FROM lineup_games lg LEFT JOIN users u ON lg.user_id = u.id
               ORDER BY lg.created_at DESC"""
        ).fetchall()
    return {"entries": [dict(r) for r in rows]}


class LeaderboardResetBody(BaseModel):
    scope: str  # 'classic' | 'salarycap' | 'both'

# /reset must come BEFORE /{item_id} — otherwise FastAPI tries int("reset") → 422
@app.delete("/api/admin/lineup-games/reset")
def admin_reset_leaderboard(body: LeaderboardResetBody, _user=Depends(require_admin)):
    if body.scope not in ("classic", "salarycap", "both"):
        raise HTTPException(400, "Invalid scope")
    with get_conn() as conn:
        if body.scope == "both":
            count = conn.execute("SELECT COUNT(*) FROM lineup_games").fetchone()[0]
            conn.execute("DELETE FROM lineup_games")
        else:
            count = conn.execute(
                "SELECT COUNT(*) FROM lineup_games WHERE mode=?", (body.scope,)
            ).fetchone()[0]
            conn.execute("DELETE FROM lineup_games WHERE mode=?", (body.scope,))
    return {"deleted": count}

@app.delete("/api/admin/lineup-games/{item_id}")
def admin_delete_lineup_game(item_id: int, _user=Depends(require_admin)):
    with get_conn() as conn:
        conn.execute("DELETE FROM lineup_games WHERE id=?", (item_id,))
    return {"ok": True}

@app.delete("/api/admin/articles/{article_id}")
def delete_article(article_id: int, user=Depends(require_admin)):
    with get_conn() as conn:
        conn.execute("DELETE FROM articles WHERE id=?", (article_id,))
    return {"ok": True}

# ── Comments ──────────────────────────────────────────────────────────────────

@app.get("/api/articles/{slug}/comments")
def list_comments(slug: str):
    with get_conn() as conn:
        art = conn.execute("SELECT id FROM articles WHERE slug=?", (slug,)).fetchone()
        if not art:
            raise HTTPException(404, "Article not found")
        rows = conn.execute(
            """SELECT c.id, c.content, c.created_at, u.username
               FROM comments c LEFT JOIN users u ON c.user_id=u.id
               WHERE c.article_id=? ORDER BY c.created_at ASC""",
            (art["id"],)
        ).fetchall()
    return {"comments": [_row(r) for r in rows]}

@app.post("/api/articles/{slug}/comments")
def add_comment(slug: str, body: CommentBody, user=Depends(get_current_user)):
    if not body.content.strip():
        raise HTTPException(400, "Comment cannot be empty")
    with get_conn() as conn:
        art = conn.execute("SELECT id FROM articles WHERE slug=? AND status='published'", (slug,)).fetchone()
        if not art:
            raise HTTPException(404, "Article not found")
        cur = conn.execute(
            "INSERT INTO comments (article_id, user_id, content) VALUES (?,?,?)",
            (art["id"], int(user["sub"]), body.content.strip())
        )
    return {"id": cur.lastrowid, "ok": True}

@app.delete("/api/comments/{comment_id}")
def delete_comment(comment_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        row = conn.execute("SELECT user_id FROM comments WHERE id=?", (comment_id,)).fetchone()
        if not row:
            raise HTTPException(404)
        if row["user_id"] != int(user["sub"]) and user.get("role") != "admin":
            raise HTTPException(403, "Yetkisiz")
        conn.execute("DELETE FROM comments WHERE id=?", (comment_id,))
    return {"ok": True}

# ── Profile & saved items ─────────────────────────────────────────────────────

@app.get("/api/profile")
def get_profile(user=Depends(get_current_user)):
    uid = int(user["sub"])
    with get_conn() as conn:
        u = conn.execute("SELECT id,email,username,role,created_at FROM users WHERE id=?", (uid,)).fetchone()
        players = conn.execute("SELECT * FROM saved_players WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
        lineups = conn.execute("SELECT * FROM saved_lineups WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
        rosters = conn.execute("SELECT * FROM saved_rosters WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
        comments = conn.execute(
            """SELECT c.id, c.content, c.created_at, a.title as article_title, a.slug as article_slug
               FROM comments c JOIN articles a ON c.article_id=a.id
               WHERE c.user_id=? ORDER BY c.created_at DESC LIMIT 20""", (uid,)
        ).fetchall()
    return {
        "user": _row(u),
        "saved_players": [_row(r) for r in players],
        "saved_lineups": [dict(r) | {"players": __import__("json").loads(r["players"])} for r in lineups],
        "saved_rosters": [dict(r) | {"roster": __import__("json").loads(r["roster_json"])} for r in rosters],
        "comments": [_row(r) for r in comments],
    }

@app.post("/api/profile/saved-players")
def save_player(body: SavePlayerBody, user=Depends(get_current_user)):
    try:
        with get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO saved_players (user_id, player_name, season) VALUES (?,?,?)",
                (int(user["sub"]), body.player_name, body.season)
            )
        return {"id": cur.lastrowid, "ok": True}
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(409, "Already saved")
        raise HTTPException(500, str(e))

@app.delete("/api/profile/saved-players/{item_id}")
def unsave_player(item_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute("DELETE FROM saved_players WHERE id=? AND user_id=?", (item_id, int(user["sub"])))
    return {"ok": True}

@app.post("/api/profile/saved-lineups")
def save_lineup(body: SaveLineupBody, user=Depends(get_current_user)):
    import json as _json
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO saved_lineups (user_id, players, score, grade, pct, label) VALUES (?,?,?,?,?,?)",
            (int(user["sub"]), _json.dumps(body.players), body.score, body.grade, body.pct, body.label)
        )
    return {"id": cur.lastrowid, "ok": True}

@app.delete("/api/profile/saved-lineups/{item_id}")
def delete_lineup(item_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute("DELETE FROM saved_lineups WHERE id=? AND user_id=?", (item_id, int(user["sub"])))
    return {"ok": True}

# ── Kadro Kaydetme — bkz. docs/online-architecture-review-and-roadmap.md Faz 1.
# roster_json şekli lineup_games.roster_json / _backfill_roster_json_once ile
# AYNI (tam oyuncu satırı) — Board Challenge'daki "sadece isim yeterli değil"
# hatasına burada tekrar düşülmesin diye kasıtlı.
@app.post("/api/rosters")
def save_roster(body: SaveRosterBody, user=Depends(get_current_user)):
    sport = (body.sport or "basketball").lower()
    if sport not in _VALID_SPORTS:
        raise HTTPException(400, f"Invalid sport: {body.sport}")
    if body.source_mode not in _VALID_SOURCE_MODES:
        raise HTTPException(400, f"Invalid source_mode: {body.source_mode}")
    valid_modes = _FOOTBALL_SHAPES if sport == "football" else _VALID_ROSTER_MODES
    if body.mode not in valid_modes:
        raise HTTPException(400, f"Invalid mode: {body.mode}")
    if not body.name.strip():
        raise HTTPException(400, "Give the roster a name")
    need = ROSTER_SIZE[sport]
    if not isinstance(body.roster, list) or len(body.roster) != need:
        raise HTTPException(400, f"Roster must have exactly {need} players")
    try:
        with get_conn() as conn:
            cur = conn.execute(
                """INSERT INTO saved_rosters
                   (user_id, name, source_mode, mode, sim_era, roster_json,
                    overall_pct, grade, sport)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (int(user["sub"]), body.name.strip()[:60], body.source_mode, body.mode,
                 body.sim_era, json.dumps(body.roster), body.overall_pct, body.grade,
                 sport),
            )
        return {"id": cur.lastrowid, "ok": True}
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(409, "You already have a saved roster with this name")
        print(f"[save_roster] unexpected error: {e}", flush=True)
        raise HTTPException(500, "Could not save this roster — please try again")

@app.delete("/api/rosters/{item_id}")
def delete_roster(item_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute("DELETE FROM saved_rosters WHERE id=? AND user_id=?", (item_id, int(user["sub"])))
    return {"ok": True}

class GameScoreBody(BaseModel):
    pct: int
    grade: str
    lineup: list = []
    mode: str = "classic"
    # Faz 4 (Online Opponent — Board Challenge): opsiyonel, eski istemciler
    # kırılmasın diye boş varsayılan. Doluysa lineup_json'a EK olarak
    # roster_json'a da yazılır — board challenge tam oyuncu satırı ister
    # (bkz. docs/online-mode-backend-prompt.md).
    roster: list = []

class CorrectionBody(BaseModel):
    player_name: str
    season: str = Field(default_factory=season_data.current_season)
    current_arch: str
    suggested_arch: str
    note: str = ""

class PatchCorrectionBody(BaseModel):
    status: str

@app.post("/api/game/score")
def save_game_score(body: GameScoreBody, user=Depends(get_current_user)):
    if not 0 <= body.pct <= 100:
        raise HTTPException(400, "Invalid score")
    if body.grade not in ("S","A","B","C","D"):
        raise HTTPException(400, "Invalid grade")
    if body.mode not in ("classic", "salarycap"):
        raise HTTPException(400, "Invalid mode")
    roster_json = json.dumps(body.roster) if body.roster else None
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO lineup_games (user_id, pct, grade, lineup_json, mode, roster_json) VALUES (?,?,?,?,?,?)",
            (int(user["sub"]), body.pct, body.grade, json.dumps(body.lineup), body.mode, roster_json),
        )
    return {"ok": True, "id": cur.lastrowid}


class SeasonResultBody(BaseModel):
    wins: int
    season_result: str   # CHAMPION | FINALS | CF | SEMI | R1 | MISSED
    sim_era: str = ""
    # /api/game/score'un döndürdüğü id — verilirse TAM O satır güncellenir.
    # Eski istemciler (id yok) için "kullanıcının son satırı" varsayımına
    # düşer, ama bu varsayım StrictMode'un dev'de efekt'i çift tetiklemesiyle
    # YANLIŞ satırı güncelleyebiliyordu (bkz. 2026-08 online-architecture
    # denetimi) — o yüzden frontend artık her zaman id gönderiyor.
    game_id: int | None = None
    # Rewrite History: doluysa bu koşu gerçek bir sezon/takımın yerine geçti
    # (bkz. api/db.py real_season/real_team notu). Board Challenge bu ikisini
    # meydan okuyana taşımak için okur.
    real_season: str | None = None
    real_team: str | None = None

_VALID_SEASON_RESULTS = {"CHAMPION", "REPEAT", "THREEPEAT", "FINALS", "CF", "SEMI", "R1", "MISSED"}

@app.post("/api/game/season-result")
def save_season_result(body: SeasonResultBody, user=Depends(get_current_user)):
    """Sezon simülasyonu sonucunu ilgili lineup_games kaydına işler."""
    if body.season_result not in _VALID_SEASON_RESULTS:
        raise HTTPException(400, "Invalid season result")
    if not 0 <= body.wins <= 82:
        raise HTTPException(400, "Invalid wins")
    with get_conn() as conn:
        if body.game_id is not None:
            row = conn.execute(
                "SELECT id FROM lineup_games WHERE id=? AND user_id=?",
                (body.game_id, int(user["sub"])),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id FROM lineup_games WHERE user_id=? ORDER BY id DESC LIMIT 1",
                (int(user["sub"]),),
            ).fetchone()
        if not row:
            return {"ok": False, "detail": "No game score to attach to"}
        conn.execute(
            "UPDATE lineup_games SET wins=?, season_result=?, sim_era=?, real_season=?, real_team=? WHERE id=?",
            (body.wins, body.season_result, body.sim_era[:32],
             (body.real_season or None), (body.real_team[:8] if body.real_team else None), row["id"]),
        )
    return {"ok": True}


@app.get("/api/leaderboard")
def get_leaderboard(limit: int = Query(50, le=100), mode: str = Query("classic")):
    if mode not in ("classic", "salarycap"):
        mode = "classic"
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT lg.pct, lg.grade, lg.lineup_json, lg.created_at, u.username,
                   lg.wins, lg.season_result, lg.sim_era, lg.mode
            FROM lineup_games lg JOIN users u ON lg.user_id = u.id
            WHERE COALESCE(lg.mode, 'classic') = ?
            ORDER BY lg.pct DESC LIMIT ?
        """, (mode, limit)).fetchall()
        # Tablonun referansı: bu kural setinde kayıtlı toplam koşu. Ön yüz
        # "kaça karşı" sorusunu bununla yanıtlıyor (brief: çıplak sayı yok).
        total = conn.execute(
            "SELECT COUNT(*) FROM lineup_games WHERE COALESCE(mode, 'classic') = ?", (mode,)
        ).fetchone()[0]
    return {"entries": [dict(r) for r in rows], "total": total}


@app.get("/api/leaderboard/me")
def get_my_leaderboard_standing(sport: str = Query("basketball", pattern="^(basketball|football)$"),
                                mode: str = Query("classic"), shape: Optional[str] = Query(None),
                                user=Depends(get_current_user)):
    """Giriş yapmış kullanıcının tablodaki yeri (UI v3 B9: "Rank on the board", "Runs"). Tablolar KOŞULARI listeler (bir kullanıcı birden çok
    satır olabilir); sıra, kullanıcının EN İYİ koşusunun o tablodaki yeri: kendisinden kesin daha iyi koşu sayısı + 1. `total`, tablonun
    `/api/leaderboard` ve `/api/football/leaderboard` ile aynı referansıdır ("N koşudan"). Koşusu yoksa rank / best_pct null.
    Basketbol: mode = classic | salarycap (lineup_games.pct). Futbol: isteğe bağlı shape (saved_rosters.overall_pct) + percentile."""
    uid = int(user["sub"])
    with get_conn() as conn:
        if sport == "basketball":
            if mode not in ("classic", "salarycap"):
                mode = "classic"
            where, args, col = "COALESCE(mode, 'classic') = ?", [mode], "pct"
            table = "lineup_games"
        else:
            where, args, col = "sport = 'football'" + (" AND mode = ?" if shape else ""), ([shape] if shape else []), "overall_pct"
            table = "saved_rosters"
        mine = conn.execute(f"SELECT COUNT(*), MAX({col}) FROM {table} WHERE user_id=? AND {where}", [uid, *args]).fetchone()
        total = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", args).fetchone()[0]
        runs, best = int(mine[0] or 0), mine[1]
        rank = None
        if runs and best is not None:
            rank = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where} AND {col} > ?", [*args, best]).fetchone()[0] + 1
    out = {"sport": sport, "mode": mode if sport == "basketball" else (shape or None), "rank": rank, "total": total,
           "runs": runs, "best_pct": best}
    if sport == "football":
        out["percentile"] = _pct_of(_chem_reference(), "score", best) if best is not None else None
    return out


# ── Fotoğraf atfı ────────────────────────────────────────────────────────────
# Görsellerin 1679/1717'si CC BY ya da CC BY-SA — atıf ZORUNLU. Arka planı
# kaldırılmış sürüm ayrıca TÜREV ESER, yani "değiştirildi" notu da gerekiyor
# (BY-SA'da türev aynı lisansla paylaşılmalı; bir web sayfasında göstermek
# için bu, görselin yanında lisansı belirtmek demek).
#
# Tek bir harita olarak dönüyor: kart başına istek atmak 1717 küçük çağrı
# demekti. Ön yüz bir kez çekip bellekte tutuyor (~120 KB, gzip ~30 KB).

@lru_cache(maxsize=1)
def _photo_credits() -> dict:
    out: dict[str, dict] = {}
    # Önce ham fotoğraflar, sonra cutout'lar — cutout varsa o kazanır
    # (türev olduğu için "modified" notunu o taşıyor).
    for name in ("football_photo_manifest.json", "football_cutout_manifest.json"):
        p = DATA / name
        if not p.exists():
            continue
        try:
            man = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for pid, v in man.items():
            if v.get("status") not in (None, "ok"):
                continue
            if not v.get("artist") and not v.get("license"):
                continue
            out[str(pid)] = {
                "artist": v.get("artist"),
                "license": v.get("license"),
                "source": v.get("source"),
                "modified": v.get("modified"),
            }
    return out


# ── Fotoğraf yerleşimi (admin) ───────────────────────────────────────────────
# Cutout'lar farklı en/boy oranlarında çıkıyor: kimi omuzdan kesilmiş, kimi
# belden, kiminde oyuncu sağa/sola kaymış. Tek bir CSS kuralı hepsine oturmuyor
# ve otomatik hizalama yüzü kırpabiliyor. Admin tek tek düzeltebilsin diye
# ölçek + konum DB'de tutuluyor; kaydı olmayan oyuncu varsayılanı kullanıyor,
# yani tablo boşken hiçbir şey değişmiyor.

class PhotoLayoutBody(BaseModel):
    player_id: int
    scale: float = 1.0
    offset_x: float = 50.0
    offset_y: float = 100.0


def _photo_layouts() -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT player_id, scale, offset_x, offset_y FROM football_photo_layout"
        ).fetchall()
    return {str(r["player_id"]): {"scale": r["scale"], "x": r["offset_x"],
                                  "y": r["offset_y"]} for r in rows}


@app.post("/api/admin/football/photo-layout")
def set_photo_layout(body: PhotoLayoutBody, user=Depends(require_admin)):
    # Aralık dışı değerler kartı bozar (0.2 ölçek görünmez, 5.0 taşırır).
    scale = max(0.5, min(2.5, float(body.scale)))
    ox = max(0.0, min(100.0, float(body.offset_x)))
    oy = max(0.0, min(100.0, float(body.offset_y)))
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO football_photo_layout
                 (player_id, scale, offset_x, offset_y, updated_at, updated_by)
               VALUES (?,?,?,?, datetime('now'), ?)
               ON CONFLICT(player_id) DO UPDATE SET
                 scale=excluded.scale, offset_x=excluded.offset_x,
                 offset_y=excluded.offset_y, updated_at=excluded.updated_at,
                 updated_by=excluded.updated_by""",
            (body.player_id, scale, ox, oy, int(user["sub"])))
    return {"ok": True, "player_id": body.player_id,
            "scale": scale, "offset_x": ox, "offset_y": oy}


@app.delete("/api/admin/football/photo-layout/{player_id}")
def reset_photo_layout(player_id: int, _user=Depends(require_admin)):
    """Varsayılana dön — satırı silmek, sıfır yazmaktan doğru."""
    with get_conn() as conn:
        conn.execute("DELETE FROM football_photo_layout WHERE player_id=?", (player_id,))
    return {"ok": True}


@lru_cache(maxsize=1)
def _cloudinary_map() -> dict:
    """player_id -> Cloudinary public_id. Yoksa boş — ön yüz yerele düşer."""
    p = DATA / "football_cloudinary.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


@app.get("/api/football/photo-credits")
def get_football_photo_credits():
    # Atıf ve barındırma haritası TEK yanıtta: ikisi de kart çizilirken lazım
    # ve ikisi de tüm oyuncular için tek seferde çekiliyor.
    c = _photo_credits()
    cdn = _cloudinary_map()
    return {
        "credits": c,
        "n": len(c),
        # Admin'in elle düzelttiği yerleşimler — kart çizerken lazım, aynı
        # çağrıda geliyor ki ekstra istek olmasın.
        "layouts": _photo_layouts(),
        "cloudinary": {"cloud_name": os.environ.get("CLOUDINARY_CLOUD_NAME")
                                     or os.environ.get("VITE_CLOUDINARY_CLOUD_NAME"),
                       "ids": cdn},
    }


# ── Futbol liderlik tablosu ──────────────────────────────────────────────────
# Basketboldaki /api/leaderboard lineup_games'ten okuyor: orada her oyun bir
# SİMÜLASYON SONUCU (galibiyet, sezon sonucu) üretiyor ve sıralama ona göre.
# Futbolda o tablo yok — kaydedilen şey kadronun kendisi. Bu yüzden sıralama
# saved_rosters üzerinden ve ölçüt kimya skoru.
#
# DİKKAT: ham skor değil PERSANTİL gösteriliyor. Ham 0-1 skorun kendi başına
# ölçeği yok; persantil "17.936 gerçek ilk-11'in yüzde kaçından iyi kurulmuş"
# demek (bkz. src/football/chem_reference.py).

@app.get("/api/football/leaderboard")
def get_football_leaderboard(limit: int = Query(50, ge=1, le=100),
                             shape: Optional[str] = Query(None)):
    q = """SELECT r.name, r.mode AS shape, r.overall_pct, r.created_at,
                  u.username, r.roster_json
           FROM saved_rosters r JOIN users u ON r.user_id = u.id
           WHERE r.sport = 'football'"""
    args: list = []
    if shape:
        q += " AND r.mode = ?"
        args.append(shape)
    q += " ORDER BY r.overall_pct DESC LIMIT ?"
    args.append(limit)
    with get_conn() as conn:
        rows = conn.execute(q, args).fetchall()

    ref = _chem_reference()
    out = []
    for r in rows:
        d = dict(r)
        try:
            roster = json.loads(d.pop("roster_json") or "[]")
        except Exception:
            roster = []
        d["squad_size"] = len(roster)
        # En güçlü üç oyuncu — tabloyu okurken kadronun ne olduğu anlaşılsın
        top = sorted(roster, key=lambda p: -(p.get("overall_score") or 0))[:3]
        d["top_players"] = [{"name": p.get("PLAYER_NAME"),
                             "arch": p.get("primary_arch")} for p in top]
        d["percentile"] = _pct_of(ref, "score", d.get("overall_pct"))
        out.append(d)
    return {"entries": out, "reference_n": (ref or {}).get("n")}


def _pct_of(ref, comp, value):
    """Ham skoru gerçek ilk-11 dağılımındaki persantile çevirir."""
    if not ref or value is None:
        return None
    q = ref["components"].get(comp, {}).get("q")
    if not q:
        return None
    lo, hi = 0, len(q) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if q[mid] <= value:
            lo = mid
        else:
            hi = mid - 1
    return lo


# ── Futbol oyuncuları ─────────────────────────────────────────────────────────
# Basketboldan TAMAMEN ayrı hat: kendi parquet'i, kendi faz bazlı sözlüğü.
# Kaynak: FotMob (bkz. src/football/fetch_fotmob.py başlığı — denenen tüm
# kaynaklar ve neden bu seçildiği orada). Satır anahtarı (PLAYER_ID, PHASE):
# iki fazı birden kapsayan oyuncu iki satır, iki ayrı arketiple.
#
# NOT: 2015/16 StatsBomb hattı (football__2015-16__player_scores.parquet,
# suggested_archetype/cluster_* kolonları) BU UÇ NOKTALAR TARAFINDAN ARTIK
# OKUNMUYOR — şeması farklı. Parquet duruyor, karşılaştırma için değerli.

FOOTBALL_PHASE_LABELS = {"gk": "Goalkeeper", "def": "Defence",
                         "mid": "Midfield", "fwd": "Attack"}


def _fb_season(season: str) -> str:
    """Sezon etiketini dosya adı biçimine çevir: "2017/2018" -> "2017-2018".

    Oyuncu kayıtları SEASON'ı EĞİK ÇİZGİYLE taşıyor ("2017/2018"), dosyalar ise
    football__2017-2018__*.parquet. Normalleştirmeden birleştirince eğik çizgi
    yol ayıracı sayılıyor: Path "football__2017" klasörünün altında
    "2018__real_xi.parquet" arıyor, bulamıyor, FileNotFoundError'a düşüyor ve
    çağıran "available: false" dönüyor. Sezon simülasyonu tam bu yüzden çarktan
    kurulan HİÇBİR kadroda açılmıyordu — panel "Simulation data is not built
    yet." yazıyordu, oysa veri yerindeydi.

    Biçim ayrıca DOĞRULANIYOR. Sezon bir sorgu parametresi ve doğrudan dosya
    adına giriyor; "../.." gibi bir değer yolu DATA dışına taşırdı.
    """
    s = str(season or "").replace("/", "-").strip()
    parts = s.split("-")
    if len(parts) != 2 or not all(p.isdigit() and len(p) == 4 for p in parts):
        raise FileNotFoundError(f"bad season: {season!r}")
    return s


def _football_seasons() -> list[str]:
    """Skorlanmış sezonlar, en yeni önce."""
    return sorted((p.name.split("__")[1] for p in DATA.glob("football__*__scores.parquet")),
                  reverse=True)


@lru_cache(maxsize=8)
def _load_football_scores(season: str) -> pd.DataFrame:
    season = _fb_season(season)
    p = DATA / f"football__{season}__scores.parquet"
    if not p.exists():
        raise FileNotFoundError(p)
    return pd.read_parquet(p)


def _football_default_season() -> str:
    ss = _football_seasons()
    return ss[0] if ss else "2025-2026"


@app.get("/api/football/players")
def get_football_players(
    season:   Optional[str] = Query(None),
    league:   Optional[str] = Query(None),
    phase:    Optional[str] = Query(None, description="gk | def | mid | fwd"),
    position: Optional[str] = Query(None, description="GK|CB|FB|DM|CM|W|ST"),
    archetype: Optional[str] = Query(None),
    team:     Optional[str] = Query(None),
    confidence: Optional[str] = Query(None, description="prototype|clear|between roles"),
    search:   Optional[str] = Query(None),
    min_minutes: Optional[int] = Query(None, ge=0),
    sort:     str = Query("primary_score"),
    limit:    int = Query(200, ge=1, le=800),
    offset:   int = Query(0, ge=0),
):
    season = season or _football_default_season()
    try:
        df = _load_football_scores(season).copy()
    except FileNotFoundError:
        return {"players": [], "total": 0,
                "message": "Run src/football/fetch_fotmob.py then build_scores.py"}

    if league:
        df = df[df["LEAGUE"] == league]
    if position:
        df = df[df["POSITION"] == position]
    if archetype:
        df = df[df["primary_arch"] == archetype]
    if team:
        df = df[df["TEAM"] == team]
    if confidence:
        df = df[df["confidence"] == confidence]
    if min_minutes:
        df = df[df["MINUTES_TOTAL"] >= min_minutes]
    if search:
        s = _fold(search)
        df = df[df["PLAYER_NAME"].map(lambda n: s in _fold(str(n)))]

    # Faz sayıları faz filtresinden ÖNCE — filtre kolonundaki "faz · sayı"
    # listesi (handoff 6a), seçilince gelecek sonuç sayısıyla aynı.
    phase_counts = {k: int(v) for k, v in df["PHASE"].value_counts().items()}
    phase_total = len(df)
    if phase:
        df = df[df["PHASE"] == phase]

    if sort in df.columns:
        df = df.sort_values(sort, ascending=(sort == "PLAYER_NAME"))

    total = len(df)
    page = df.iloc[offset:offset + limit]

    # Kart hem arketip kırılımını (score_*) hem ham metrikleri (_90 ve türetilmiş
    # oranlar) gösterdiği için satırın tamamı gidiyor — ayrı bir detay çağrısı
    # gerekmiyor, sayfa tek istekte tam çalışıyor.
    drop = [c for c in page.columns if c.startswith("cover_")]
    return {
        "players": json.loads(page.drop(columns=drop).to_json(orient="records")),
        "total": total,
        "phase_counts": phase_counts,
        "phase_total": phase_total,
        "season": season,
        "phase_labels": FOOTBALL_PHASE_LABELS,
    }


@app.get("/api/football/players/{player_id}/career")
def get_football_career(player_id: int):
    """Oyuncunun skorlanmış tüm sezonları — kartın Career sekmesi.

    Sezonlar ayrı parquet'lerde tutulduğu için hepsi taranıyor; sezon sayısı
    az (arşiv 2016/17'ye kadar) ve dosyalar lru_cache'te, maliyet önemsiz.
    """
    out = []
    for s in _football_seasons():
        try:
            df = _load_football_scores(s)
        except FileNotFoundError:
            continue
        hit = df[df["PLAYER_ID"] == player_id]
        # NaN korumasi ZORUNLU: parquet'te eksik hucre NaN geliyor ve NaN
        # JSON'a serialize edilemiyor — endpoint komple 500 veriyordu
        # ("Out of range float values are not JSON compliant"), yani kartin
        # Career sekmesi hicbir oyuncuda calismiyordu.
        def _f(v):
            return float(v) if pd.notna(v) else None

        def _s(v):
            return str(v) if pd.notna(v) else None

        for _, r in hit.iterrows():
            out.append({
                "SEASON": _s(r["SEASON"]), "LEAGUE": _s(r["LEAGUE"]), "TEAM": _s(r["TEAM"]),
                "PHASE": _s(r["PHASE"]), "POSITION": _s(r["POSITION"]),
                "MINUTES_TOTAL": _f(r["MINUTES_TOTAL"]),
                "APPS": int(r["APPS"]) if pd.notna(r.get("APPS")) else None,
                "primary_arch": _s(r["primary_arch"]),
                "primary_score": _f(r.get("primary_score")),
                # Kartin "Overall Trajectory" grafigi ve sezon satirindaki not
                # bunu istiyor; eskiden hic donmuyordu.
                "overall_score": _f(r.get("overall_score")),
                "goals_90": _f(r.get("goals_90")),
                "assists_90": _f(r.get("assists_90")),
                # UI v3 tablosu (B15): kolon adları ham parquet kolonlarından
                # kısaltıldı; hepsi 90 dakika başına, per_90 listesi bunu söylüyor.
                "xg_xa_90": _f(r.get("xg_and_xa_90")),
                "dribbles_90": _f(r.get("dribbles_succeeded_90")),
                "crosses_90": _f(r.get("accurate_crosses_90")),
                "CLEAN_SHEETS": _f(r.get("CLEAN_SHEETS")),
            })
    out.sort(key=lambda x: str(x["SEASON"]), reverse=True)
    return {"player_id": player_id, "seasons": out,
            "per_90": ["goals_90", "assists_90", "xg_xa_90", "dribbles_90", "crosses_90"]}


# ── Futbol oyuncu profili (UI v3: B8, B13, B16, B17, B18) ───────────────────
@lru_cache(maxsize=1)
def _fb_profile():
    """src/football/profile.py — rol profili, açıklama, benzerler (saf fonksiyonlar)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "fb_profile", ROOT / "src" / "football" / "profile.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@lru_cache(maxsize=1)
def _fb_affinity_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "fb_affinity", ROOT / "src" / "football" / "affinity.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _football_player_row(player_id: int, season: Optional[str]):
    """(season, df, row). Sezon verilmediyse oyuncunun BULUNDUĞU en yeni sezon
    (emekli/ayrılmış oyuncu en yeni sezonda yoksa 404 yerine son sezonu gelir).
    Bir sezonda birden çok satır varsa (ara transfer, iki faz) en çok dakikalı."""
    cands = [_fb_season(season)] if season else _football_seasons()
    for s_ in cands:
        try:
            df = _load_football_scores(s_)
        except FileNotFoundError:
            continue
        hit = df[df["PLAYER_ID"] == player_id]
        if not hit.empty:
            row = hit.sort_values("MINUTES_TOTAL", ascending=False,
                                  na_position="last").iloc[0]
            return s_, df, row
    raise HTTPException(status_code=404, detail="player not found")


@app.get("/api/football/players/{player_id}")
def get_football_player(player_id: int, season: Optional[str] = Query(None)):
    """Tek oyuncu: /players listesindeki satırla AYNI biçim + sıra, rol profili,
    açıklama. Eskiden istemci ?name= ile arayıp PLAYER_ID eşliyordu."""
    P = _fb_profile()
    s_, df, row = _football_player_row(player_id, season)
    drop = [c for c in df.columns if c.startswith("cover_")]
    out = json.loads(row.drop(labels=drop).to_json())
    rank, pool = P.rank_in_phase(df, row)
    prof = P.role_profile(df, row)
    p = _load_path_mtime(DATA / f"football__{s_}__scores.parquet")
    out.update({
        "season": s_, "rank": rank, "pool": pool,
        "role_profile": prof["role_profile"], "peer_group": prof["peer_group"],
        "description": P.description(row, prof, p),
    })
    return _json_safe(out)


def _load_path_mtime(path) -> Optional[str]:
    """Dosyanın son güncelleme günü (YYYY-MM-DD) — açıklamadaki 'Updated' tarihi."""
    try:
        from datetime import timezone as _tz
        return datetime.fromtimestamp(path.stat().st_mtime, tz=_tz.utc).date().isoformat()
    except OSError:
        return None


@app.get("/api/football/players/{player_id}/similar")
def get_football_similar(player_id: int, season: Optional[str] = Query(None),
                         limit: int = Query(3, ge=1, le=20)):
    """'Plays like': aynı faz + aynı sezon, merkezlenmiş kosinüs (src/football/profile.py).
    Yanıt düz liste: [{player_id, name, primary_arch, match_pct}]."""
    _s, df, row = _football_player_row(player_id, season)
    if not isinstance(row.get("primary_arch"), str):
        return []
    return _fb_profile().similar_players(df, row, limit)


# ── Futbol çark oyunu ─────────────────────────────────────────────────────────
# Basketbol tarafındaki /api/game/* akışının futbol karşılığı: çark sezon+takım
# seçer, oyuncu o takımın kadrosundan alınır, XI dolunca kimya hesaplanır.
#
# İKİ MOD (kullanıcı kararı):
#   league  — çark yalnızca seçilen ligin takımlarını içerir
#   open    — üç lig birden tek havuzda; Barcelona'dan sonra Newcastle çıkabilir
#
# BASKETBOLDAN AYRILAN NOKTA: futbolda dizilişin kendisi bir kısıt. Basketbolda
# beş slot her zaman PG/SG/SF/PF/C; burada hangi slotların doldurulacağı seçilen
# dizilişe bağlı (4-3-3 ile 3-5-2 farklı faz sayıları ister), o yüzden çark
# çevrilmeden önce diziliş belirlenmiş olmalı.

@app.get("/api/football/game/teams")
def football_game_teams(
    season: Optional[str] = Query(None, description="verilmezse TÜM sezonların geçerli çiftleri"),
    league: Optional[str] = Query(None, description="verilirse çark tek lige kısıtlanır"),
    min_players: int = Query(11, ge=1, description="çarkta çıkabilmesi için gereken kadro derinliği"),
):
    """Çark havuzu — GEÇERLİ (sezon, kulüp) çiftleri.

    Yıl çarkı eklenince kritik hale geldi: sezon ve takım BAĞIMSIZ seçilirse
    var olmayan bir çift çıkabiliyor (La Liga'da yalnız 2025/26 var ama çark
    2022/23'ü de öneriyordu) ve kullanıcı boşa spin harcıyor. Bu yüzden istemci
    iki çarkı ayrı ayrı döndürmüyor: buradan gelen geçerli çiftlerden birini
    seçip iki çarkı da o sonuca sürüyor.

    min_players eşiği: kadrosu sığ bir takım çarkta çıkarsa oyuncu listesi boş
    gelir (basketbol tarafında '2TM/TOT' sözde-takımlarının yarattığı sorunun
    aynısı).
    """
    seasons = [season] if season else _football_seasons()
    rows, leagues = [], set()
    for s in seasons:
        try:
            df = _load_football_scores(s)
        except FileNotFoundError:
            continue
        df = df[df["primary_arch"].notna()]
        if league:
            df = df[df["LEAGUE"] == league]
        if df.empty:
            continue
        leagues |= set(df["LEAGUE"].dropna().unique().tolist())
        g = (df.drop_duplicates(["PLAYER_ID", "TEAM"])
               .groupby(["LEAGUE", "TEAM"]).size().rename("n").reset_index())
        g = g[g["n"] >= min_players]
        for r in g.itertuples():
            rows.append({"team": r.TEAM, "league": r.LEAGUE,
                         "season": s, "players": int(r.n)})

    rows.sort(key=lambda x: (x["season"], x["league"], x["team"]))
    return {
        "mode": "league" if league else "open",
        "pairs": rows,                                   # geçerli (sezon, kulüp)
        "teams": sorted({r["team"] for r in rows}),       # çark animasyonu için
        "seasons": sorted({r["season"] for r in rows}, reverse=True),
        "leagues": sorted(leagues),
    }


@app.get("/api/football/game/players")
def football_game_players(
    team: str = Query(...),
    season: Optional[str] = Query(None),
    phase: Optional[str] = Query(None, description="boş bırakılırsa tüm fazlar"),
):
    """Çarkta çıkan takımın seçilebilir oyuncuları.

    Kaleci de döner (XI'in 11. adamı) ama kimya hesabına girmez — bkz.
    src/football/affinity.lineup_fit.
    """
    season = season or _football_default_season()
    try:
        df = _load_football_scores(season)
    except FileNotFoundError:
        return {"players": [], "team": team, "season": season}
    df = df[(df["TEAM"] == team) & df["primary_arch"].notna()]
    if phase:
        df = df[df["PHASE"] == phase]
    if df.empty:
        return {"players": [], "team": team, "season": season}

    # Bir sezonda iki mevkide yeterli dakika alan oyuncu skor tablosunda İKİ
    # SATIR: (Hector, FB) ve (Hector, CM). Skorlama için doğru — adam iki işi
    # farklı yapıyor — ama OYUN için bir satır bir oyuncu demek. Tekilleştirmeden
    # çarkta aynı kişi iki kez çıkıyor (2023-24'te ~111 oyuncu, beş ligde de),
    # biri seçilince öbürü ölü bir satır olarak listede kalıyordu.
    # En çok dakika aldığı mevki = asıl mevkisi, o satır kalır.
    # PHASE burada mevki grubu (gk/def/mid/fwd), transfer dönemi değil — yani
    # yineleme TAM OLARAK iki farklı faz demek. PHASE'i tekilleştirme anahtarına
    # koymak yinelemeyi olduğu gibi bırakırdı; anahtar yalnız PLAYER_ID.
    if "MINUTES_TOTAL" in df.columns:
        df = df.sort_values("MINUTES_TOTAL", ascending=False)
    df = df.drop_duplicates(subset=["PLAYER_ID"], keep="first")

    df = df.sort_values("overall_score", ascending=False)
    keep = ["PLAYER_ID", "PLAYER_NAME", "TEAM", "LEAGUE", "SEASON", "PHASE",
            "POSITION", "MINUTES_TOTAL", "APPS", "primary_arch", "primary_score",
            "alt_arch", "overall_score", "confidence", "goals_90", "assists_90",
            "CLEAN_SHEETS"]
    keep = [c for c in keep if c in df.columns]
    return {
        "season": season, "team": team,
        "players": json.loads(df[keep].to_json(orient="records")),
    }


# ── Futbol XI uyumu ───────────────────────────────────────────────────────────
# Basketbol tarafındaki /api/lineup-compat + /api/affinity'nin futbol karşılığı.
# DURUM: ALTYAPI — ağırlıklar ve önsel matris henüz ground truth'a karşı
# kalibre edilmedi, arayüz bunu açıkça belirtmeli.

@lru_cache(maxsize=4)
def _load_football_affinity(season: str):
    """Ampirik arketip-arketip uyum matrisi (gerçek maç sonuçlarından).
    Yoksa None — o zaman skorlayıcı elle-yazılmış önsele düşer."""
    season = _fb_season(season)
    p = DATA / f"football__{season}__affinity.parquet"
    if not p.exists():
        return None
    return pd.read_parquet(p)


def _football_affinity_diag(season: str) -> dict:
    p = DATA / f"football__{season}__affinity_diag.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


@app.get("/api/football/affinity")
def get_football_affinity(season: Optional[str] = Query(None)):
    """Uyum matrisi + hangi çiftin ölçüldüğü/önselden geldiği."""
    import importlib.util
    season = season or _football_default_season()
    spec = importlib.util.spec_from_file_location(
        "fb_roles", ROOT / "config" / "football_roles.py")
    roles = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roles)

    emp = _load_football_affinity(season)
    names = sorted(roles.ROLE_SLOTS and
                   {a for slot in roles.ROLE_SLOTS.values() for a in slot})
    pairs = []
    for i, a in enumerate(names):
        for b in names[i:]:
            e = None
            if emp is not None and a in emp.index and b in emp.columns:
                v = emp.loc[a, b]
                e = None if pd.isna(v) else round(float(v), 4)
            pr = roles.affinity_prior(a, b)
            if e is None and pr == 0:
                continue
            pairs.append({"a": a, "b": b, "empirical": e,
                          "prior": round(pr, 3),
                          "source": "empirical" if e is not None else "prior"})
    pairs.sort(key=lambda x: -(x["empirical"] if x["empirical"] is not None
                               else x["prior"]))
    return {
        "season": season,
        "has_empirical": emp is not None,
        "diagnostics": _football_affinity_diag(season),
        "role_slots": {k: v for k, v in roles.ROLE_SLOTS.items()},
        "shapes": roles.VALID_SHAPES,
        "pairs": pairs,
        "note": "Infrastructure build — weights are not yet calibrated "
                "against ground truth.",
    }


@app.get("/api/football/best-xi")
def get_football_best_xi(
    season: Optional[str] = Query(None),
    shape: str = Query("4-3-3"),
    league: Optional[str] = Query(None),
    team: Optional[str] = Query(None),
    quality_weight: float = Query(0.35, ge=0.0, le=1.0),
    restarts: int = Query(4, ge=1, le=10),
):
    """Havuzdan verilen dizilişe en uyumlu 10 saha oyuncusu (kaleci hariç)."""
    import importlib.util
    season = season or _football_default_season()
    try:
        df = _load_football_scores(season)
    except FileNotFoundError:
        return {"error": "no season data"}

    df = df[df.get("qualified", True) & df["primary_arch"].notna()]
    if league:
        df = df[df["LEAGUE"] == league]
    if team:
        df = df[df["TEAM"] == team]
    if df.empty:
        return {"error": "no players match the filters"}

    spec = importlib.util.spec_from_file_location(
        "fb_affinity", ROOT / "src" / "football" / "affinity.py")
    aff = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aff)

    res = aff.best_xi(df.to_dict("records"), shape=shape,
                      emp=_load_football_affinity(season),
                      quality_weight=quality_weight, restarts=restarts)
    res["season"] = season
    res["pool_size"] = int(len(df))
    # Aynı gerçek ilk-11 dağılımına karşı persantil (lineup-fit ile aynı referans)
    if isinstance(res.get("fit"), dict):
        res["fit"]["reference"] = _chem_percentiles(res["fit"])
        # B20: birim çubukları. Best-XI yalnız 10 saha oyuncusu seçiyor; kaleci
        # slot sisteminde yok, o yüzden havuzun en yüksek puanlı kalecisi.
        outfield = [p for p in df.to_dict("records")
                    if p["PLAYER_ID"] in {x["PLAYER_ID"] for x in res.get("players", [])}]
        gks = df[df["PHASE"] == "gk"].sort_values("overall_score", ascending=False)
        gk = gks.iloc[0].to_dict() if not gks.empty else None
        res["goalkeeper"] = (None if gk is None else {
            "PLAYER_ID": int(gk["PLAYER_ID"]), "PLAYER_NAME": gk["PLAYER_NAME"],
            "TEAM": gk.get("TEAM"), "primary_arch": gk.get("primary_arch"),
            "overall_score": gk.get("overall_score")})
        res["fit"]["units"] = aff.unit_bars(outfield, gk)
        # B19: en yakın gerçek ilk 11 (aynı sezon, gerçek maç dizilişleri).
        try:
            real = _load_football_real_xi(season)
        except FileNotFoundError:
            real = None
        archs = [p["primary_arch"] for p in res.get("players", [])]
        if gk is not None and isinstance(gk.get("primary_arch"), str):
            archs = [gk["primary_arch"]] + archs
        res["closest_real"] = aff.closest_real(archs, real, res.get("shape"))
    return _json_safe(res)


@lru_cache(maxsize=4)
def _load_football_real_xi(season: str) -> pd.DataFrame:
    season = _fb_season(season)
    p = DATA / f"football__{season}__real_xi.parquet"
    if not p.exists():
        raise FileNotFoundError(p)
    return pd.read_parquet(p)


@app.get("/api/football/real-xi")
def get_football_real_xi(
    season: Optional[str] = Query(None),
    league: Optional[str] = Query(None),
    team: Optional[str] = Query(None),
    result: Optional[str] = Query(None, description="W|D|L"),
    sort: str = Query("chemistry"),
    limit: int = Query(60, ge=1, le=300),
):
    """Sahada oynanmış gerçek ilk 11'ler + o maçın sonucu + bizim kimya skorumuz.

    Basketbolun 'Real lineups' sekmesinin karşılığı ama daha zengin: orada
    beşli+net rating var, burada gerçek bir maçın kadrosu ve sonucu.

    Yanıttaki `validation` bloğu motorun kendi kendini sınadığı yer. Kritik
    sayı `chemistry_partial`: kalite sabit tutulduğunda kimyanın gol farkıyla
    korelasyonu. Ham korelasyon yanıltıcı çünkü yüksek kimyalı XI'ler zaten
    yüksek kaliteli oluyor.
    """
    import numpy as _np
    season = season or _football_default_season()
    try:
        df = _load_football_real_xi(season)
    except FileNotFoundError:
        return {"lineups": [], "message": "Run src/football/real_xi.py"}

    full = df
    if league:
        df = df[df["league"] == league]
    if team:
        df = df[df["team"] == team]
    if result:
        df = df[df["result"] == result.upper()]

    def _partial(a, b, c):
        ra = a - _np.polyval(_np.polyfit(c, a, 1), c)
        rb = b - _np.polyval(_np.polyfit(c, b, 1), c)
        return float(_np.corrcoef(ra, rb)[0, 1])

    val = {}
    if len(full) > 30:
        x = full["chemistry"].to_numpy(float)
        y = full["goal_diff"].to_numpy(float)
        q = full["avg_quality"].to_numpy(float)
        val = {
            "n": int(len(full)),
            "chemistry_raw": round(float(_np.corrcoef(x, y)[0, 1]), 3),
            "quality_raw": round(float(_np.corrcoef(q, y)[0, 1]), 3),
            "chemistry_partial": round(_partial(x, y, q), 3),
            "chemistry_quality_overlap": round(float(_np.corrcoef(x, q)[0, 1]), 3),
        }

    if sort in df.columns:
        df = df.sort_values(sort, ascending=(sort == "goal_diff" and False))
    page = df.head(limit)
    return {
        "season": season,
        "total": int(len(df)),
        "validation": val,
        "teams": sorted(full["team"].dropna().unique().tolist()),
        "leagues": sorted(full["league"].dropna().unique().tolist()),
        "lineups": json.loads(page.to_json(orient="records")),
    }


@app.get("/api/football/search")
def football_player_search(
    q: str = Query(..., min_length=1),
    season: Optional[str] = Query(None),
    phase: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=40),
    photos_only: bool = Query(False, description="yalnızca fotoğrafı olanlar"),
):
    """Oyuncu otomatik tamamlama (Custom XI, Compare, fotoğraf yerleşimi).

    season="all" TÜM sezonlarda arar ve oyuncu başına en iyi satırı döndürür.
    Buna ihtiyaç fotoğraf yerleşimi sayfasından geldi: yerleşim oyuncu
    kimliğine göre saklanıyor ve kartın çıktığı her yerde geçerli, ama
    fotoğrafı olan 2763 oyuncunun 1965'i güncel sezonda YOK — tek sezonluk
    aramayla o sayfa fotoğrafların ancak %29'una ulaşabiliyordu.

    Sezon verilmezse eski davranış (güncel sezon) korunuyor; XI kuran çağıranlar
    zaten sezonu açıkça geçiyor ve tek sezonda kalmaları gerekiyor."""
    if (season or "").lower() == "all":
        frames = []
        for sname in _football_seasons():
            try:
                frames.append(_load_football_scores(sname))
            except FileNotFoundError:
                continue
        if not frames:
            return {"players": []}
        df = pd.concat(frames, ignore_index=True)
        # Aynı oyuncu on sezonda on kez çıkmasın: en iyi sezonu temsilci olsun.
        df = (df[df["primary_arch"].notna()]
              .sort_values("overall_score", ascending=False)
              .drop_duplicates("PLAYER_ID"))
    else:
        season = season or _football_default_season()
        try:
            df = _load_football_scores(season)
        except FileNotFoundError:
            return {"players": []}
        df = df[df["primary_arch"].notna()]
    if phase:
        df = df[df["PHASE"] == phase]
    if photos_only:
        # Fotoğraf yerleşimi sayfası için: fotoğrafı olmayan oyuncuda
        # ayarlanacak bir şey yok, listede durması ölü sonuç demek.
        # Tüm sezonlarda 5146 oyuncunun 2489'unun fotoğrafı var.
        # _photo_credits ile AYNI kaynak: sayfadaki "no photo" mesajını da o
        # belirliyor, ayrı bir küme kullanmak ikisini ayrıştırırdı.
        with_photo = {int(k) for k in _photo_credits()}
        df = df[df["PLAYER_ID"].astype(int).isin(with_photo)]
    s = _fold(q)
    df = df[df["PLAYER_NAME"].map(lambda n: s in _fold(str(n)))]
    df = df.sort_values("overall_score", ascending=False).head(limit)
    # goals_90/assists_90: sezon simülasyonu takım golünü oyunculara bunlarla
    # dağıtıyor — Custom XI'den de simülasyona gidilebildiği için burada da lazım.
    keep = ["PLAYER_ID", "PLAYER_NAME", "TEAM", "LEAGUE", "PHASE", "POSITION",
            "primary_arch", "overall_score", "goals_90", "assists_90"]
    return {"players": json.loads(df[[c for c in keep if c in df.columns]]
                                  .to_json(orient="records"))}


class FootballLineupBody(BaseModel):
    player_ids: list[int]
    season: str | None = None
    # Çark oyunu FARKLI SEZONLARDAN oyuncu veriyor (Pogba 2018/19 + Salah
    # 2025/26 aynı XI'de olabilir). Tek sezonun tablosunda arayınca oyuncuların
    # çoğu bulunamıyor, kimya NaN dönüyordu. entries verilirse her oyuncu KENDİ
    # sezonundan çekilir; verilmezse eski (tek sezon) davranış korunur.
    entries: list[dict] | None = None


# ── Kimya persantili ─────────────────────────────────────────────────────────
# Kimyayı "sonuç tahmini" olarak sunmuyoruz: 17.936 gerçek ilk-11'de ölçüldü,
# kadro kalitesi kontrol edilince etki ayrıştırılamıyor (bkz.
# src/football/chem_reference.py docstring). Cevaplanabilir soru şu: bu XI
# gerçekte sahaya çıkmış kadrolara ne kadar benziyor? Referans dağılım gerçek.

def _json_safe(o):
    """NaN/Inf -> None. Yanıtta tek bir NaN kalırsa FastAPI 500 veriyor
    ('Out of range float values are not JSON compliant'). Skorlanmamış bir
    oyuncu XI'e karışınca (ID eşleşip overall_score boş olunca) tam olarak
    bu oluyordu — kullanıcı sebebini göremeden istek patlıyordu."""
    if isinstance(o, float):
        return None if (o != o or o in (float("inf"), float("-inf"))) else o
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    return o


@lru_cache(maxsize=1)
def _chem_reference() -> dict | None:
    p = DATA / "football__chem_reference.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _chem_percentiles(fit: dict) -> dict | None:
    ref = _chem_reference()
    if not ref or "error" in fit:
        return None
    out = {"n": ref["n"], "seasons": len(ref["seasons"])}
    for k, comp in ref["components"].items():
        v = fit.get(k)
        if v is None:
            continue
        q = comp["q"]
        # q artan sıralı: kaç eşiği geçtiysek persantil o
        lo, hi = 0, len(q) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if q[mid] <= v:
                lo = mid
            else:
                hi = mid - 1
        out[k] = lo
    return out


@app.post("/api/football/lineup-fit")
def post_football_lineup_fit(body: FootballLineupBody):
    """Elle seçilmiş oyuncular için uyum skoru (kaleci sessizce atılır)."""
    import importlib.util
    season = body.season or _football_default_season()

    if body.entries:
        # Sezon bazında grupla, her grubu kendi tablosundan çek.
        # Parquet içindeki SEASON "2018/2019", dosya adı ve API anahtarı
        # "2018-2019". Frontend oyuncunun SEASON alanını olduğu gibi
        # gönderiyor, burada tek biçime indiriliyor.
        want: dict[str, set[int]] = {}
        for e in body.entries:
            pid, s = e.get("player_id"), e.get("season") or season
            if pid is None:
                continue
            want.setdefault(str(s).replace("/", "-"), set()).add(int(pid))
        parts = []
        for s, ids in want.items():
            try:
                dfs = _load_football_scores(s)
            except FileNotFoundError:
                continue
            hit = dfs[dfs["PLAYER_ID"].isin(ids)]
            if not hit.empty:
                # Aynı oyuncu ara transferde iki satır olabilir — daha çok
                # dakika oynadığı yeri al.
                hit = (hit.sort_values("MINUTES_PHASE", ascending=False)
                          .drop_duplicates("PLAYER_ID"))
                parts.append(hit)
        if not parts:
            return {"error": "no matching players"}
        sel = pd.concat(parts, ignore_index=True)
    else:
        try:
            df = _load_football_scores(season)
        except FileNotFoundError:
            return {"error": "no season data"}
        sel = df[df["PLAYER_ID"].isin(body.player_ids)]
        if sel.empty:
            return {"error": "no matching players"}

    # Kaç oyuncu bulunamadı — arayüz sessizce yanlış skor göstermesin.
    missing = len(set(body.player_ids)) - int(sel["PLAYER_ID"].nunique())

    spec = importlib.util.spec_from_file_location(
        "fb_affinity", ROOT / "src" / "football" / "affinity.py")
    aff = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aff)

    # Ampirik çift matrisi sezona özgü — karışık sezonlu XI'de hangisini
    # kullanacağımız belirsiz, o yüzden yalnız tek sezonluk çağrıda veriliyor.
    emp = None if body.entries else _load_football_affinity(season)
    fit = aff.lineup_fit(sel.to_dict("records"), emp)
    fit["season"] = season
    fit["missing"] = missing
    fit["reference"] = _chem_percentiles(fit)
    if "error" not in fit:
        rows_ = sel.to_dict("records")
        gk_ = next((r for r in rows_ if r.get("PHASE") == "gk"), None)
        fit["units"] = aff.unit_bars(rows_, gk_)
    fit["players"] = json.loads(
        sel[["PLAYER_ID", "PLAYER_NAME", "TEAM", "PHASE", "POSITION",
             "primary_arch", "overall_score"]].to_json(orient="records"))
    return _json_safe(fit)


# ── Sezon simülasyonu kurulumu ───────────────────────────────────────────────
# Basketbol tarafındaki leagueSim.js 30 takımın roster'ını tek tek çekip
# client'ta reyting hesaplıyor. Futbolda buna gerek yok: her kulübün gerçek
# ilk-11'leri zaten real_xi'de skorlanmış durumda, ortalamaları doğrudan
# takım gücü. Tek bir istekte lig + katsayı + kulüp güçleri dönüyor.

@lru_cache(maxsize=1)
def _sim_coeffs() -> dict:
    p = DATA / "football__sim_coeffs.json"
    if not p.exists():
        raise FileNotFoundError(p)
    return json.loads(p.read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def _club_strength(season: str) -> list[dict]:
    """Kulüp başına gerçek XI'lerinden ortalama kalite/kimya."""
    df = _load_football_real_xi(season)
    df = df[df["known_players"] >= 9]
    g = (df.groupby(["league", "team"])
           .agg(matches=("match_id", "size"), quality=("avg_quality", "mean"),
                chemistry=("chemistry", "mean"), gf=("goals_for", "mean"),
                ga=("goals_against", "mean"))
           .reset_index())
    # 15 maçın altında ortalama gürültülü — havuza alma
    g = g[g["matches"] >= 15]
    return [{"league": r.league, "team": r.team, "matches": int(r.matches),
             "quality": round(float(r.quality), 4),
             "chemistry": round(float(r.chemistry), 4),
             "gf": round(float(r.gf), 2), "ga": round(float(r.ga), 2)}
            for r in g.itertuples()]


# ── Futbol kafa kafaya odaları ───────────────────────────────────────────────
# Basketbolun game_rooms'undan AYRI bir hat. Orada iki NBA takımından canlı
# sırayla draft ediliyor ve durum bir websocket state machine'de tutuluyor
# (api/game_ws.py, 1150 satır). Futbolda daha basit ve daha sağlam bir model
# seçildi: her oyuncu kendi XI'ini KURUP GÖNDERİYOR, iki taraf da gönderince
# eşleşme SUNUCUDA çözülüyor.
#
# Neden sunucuda: sonucu istemcide hesaplamak, oyuncunun kendi skorunu
# bildirmesi demek olurdu. Kalite/kimya da burada hesaplanıyor — gönderilen
# şey yalnızca oyuncu kimlikleri.
#
# Same Screen bu uçları HİÇ kullanmıyor: tek cihazda iki kadro var, sonuç
# tarayıcıda headToHead.js ile üretiliyor. Oda yalnızca iki ayrı cihaz
# gerektiğinde (friend / online) devreye giriyor.

_H2H_MODES = {"friend", "online"}
_XI_SIZE = 11


class H2HCreateBody(BaseModel):
    # Draft uzunluğu: "xi" (yalnız ilk 11) | "squad" (11 + 7 yedek, menajer dahil).
    length: str = "xi"
    counters: bool = False      # karşı-jokerler + 15 sn pencere
    mode: str = "friend"
    season: str | None = None
    name: str | None = None


class H2HSquadBody(BaseModel):
    # [{player_id, season, slot}] — çark karışık sezonlu XI kurabildiği için
    # her oyuncu kendi sezonunu taşıyor (bkz. lineup-fit entries).
    #
    # shape ve her entry'nin slot'u ZORUNLU. Öncesinde sunucu yalnız "11 tane
    # mi?" diye bakıyordu — yani elle hazırlanmış bir istek kalecisiz, 11
    # forvetli bir kadro gönderip skorlatabiliyordu, aynı kişiyi iki kez
    # sayabiliyordu. Doğrulamayı isteğe bağlı yapmak açığı kapatmaz: atlayan
    # istek yine doğrulanmadan geçerdi. İstemci draft ettiği XI'i zaten
    # slotlarıyla biliyor, göndermemesi için bir sebep yok.
    entries: list[dict]
    shape: str
    name: str | None = None


@lru_cache(maxsize=1)
def _draft_rules():
    """src/football/draft_rules.py — diziliş, slot uygunluğu, ceza, draft sırası.

    frontend/src/game/football/{formations,positions,draft}.js'in sunucu
    kopyası; parite tests/test_draft_parity.py'de iki tarafı da koşturarak
    doğrulanıyor. lru_cache: her istekte dosyayı yeniden exec etmeyelim."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "fb_draft_rules", ROOT / "src" / "football" / "draft_rules.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _h2h_code(n: int = 6) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # I, O, 0, 1 yok
    return "".join(secrets.choice(alphabet) for _ in range(n))


def _h2h_row(code: str):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM football_h2h_rooms WHERE room_code=?", (code,)).fetchone()


def _score_squad(entries: list[dict], fallback_season: str) -> dict | None:
    """Gönderilen XI'i sunucuda skorla: kalite + kimya.

    SeasonPanel'deki tanımla birebir aynı olmalı — kalite XI'in ortalama
    overall_score'u, kimya lineup_fit'in skoru. Farklı olursa iki mod farklı
    sayılar üretir ve kullanıcı hangisine bakacağını bilemez.
    """
    want: dict[str, set[int]] = {}
    for e in entries:
        pid = e.get("player_id")
        if pid is None:
            continue
        s = str(e.get("season") or fallback_season).replace("/", "-")
        want.setdefault(s, set()).add(int(pid))

    parts = []
    for s, ids in want.items():
        try:
            df = _load_football_scores(s)
        except FileNotFoundError:
            continue
        hit = df[df["PLAYER_ID"].isin(ids)]
        if not hit.empty:
            parts.append(hit.sort_values("MINUTES_PHASE", ascending=False)
                            .drop_duplicates("PLAYER_ID"))
    if not parts:
        return None
    sel = pd.concat(parts, ignore_index=True)

    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "fb_affinity", ROOT / "src" / "football" / "affinity.py")
    aff = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aff)
    fit = aff.lineup_fit(sel.to_dict("records"))
    if "error" in fit:
        return None

    q = pd.to_numeric(sel["overall_score"], errors="coerce").mean()
    q = float(q) if q == q else 0.5
    return {
        # quality_raw = kırpılmamış ortalama. Pozisyon cezası çağıranda
        # uygulanıyor (slot bilgisi orada) ve buildSide gibi TEK kırpma
        # istiyoruz: clamp(ortalama − ceza). Burada kırpıp orada çıkarmak
        # ortalama 0.95'i aştığında farklı sonuç verirdi.
        "quality_raw": q,
        "quality": float(max(0.25, min(0.95, q))),
        "chemistry": float(fit.get("score") or 0.65),
        "found": int(sel["PLAYER_ID"].nunique()),
        "players": json.loads(sel[["PLAYER_ID", "PLAYER_NAME", "PHASE",
                                   "POSITION", "primary_arch"]]
                              .to_json(orient="records")),
    }


def _resolve_h2h(row) -> dict:
    """İki kadro da geldiyse elemeyi çöz. Sonuç bir kez üretilir ve saklanır."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "fb_tie", ROOT / "src" / "football" / "tie.py")
    tie = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tie)

    p1 = json.loads(row["p1_squad_json"])
    p2 = json.loads(row["p2_squad_json"])
    a = {"name": row["p1_name"] or "Player 1", **p1["side"]}
    b = {"name": row["p2_name"] or "Player 2", **p2["side"]}
    coeffs = _sim_coeffs()

    # Tohum oda koduna bağlı — aynı oda her sorguda AYNI sonucu vermeli,
    # yoksa sayfayı yenileyen oyuncu farklı bir skor görür.
    seed = int.from_bytes(row["room_code"].encode()[:4], "big")
    result = tie.play_tie(coeffs, a, b, seed=seed)
    result["odds"] = tie.tie_odds(coeffs, a, b, runs=400, seed=seed)
    result["sides"] = {"a": a, "b": b}
    return result


def _h2h_username(uid) -> str | None:
    """Hesabın kullanıcı adı. Oda satırında isim yoksa (create/join isim
    göndermiyor) görünen ad buradan türetilir."""
    if not uid:
        return None
    with get_conn() as conn:
        r = conn.execute("SELECT username FROM users WHERE id=?", (int(uid),)).fetchone()
    return r["username"] if r else None


def _h2h_name(row, slot: str) -> str | None:
    """slot: "p1" | "p2". Satırdaki isim, yoksa hesabın kullanıcı adı."""
    return row[slot + "_name"] or _h2h_username(row[slot + "_user_id"])


def _record_h2h_result(row, result: dict) -> None:
    """Biten elemeyi kalıcı tabloya yaz (rekor ve ileride sıralama için).

    Hem kadro-gönder yolu hem canlı draft yolu çağırıyor — iki yol aynı
    kaydı bırakmalı. Yazma hatası elemenin kendisini bozmasın: oyuncu sonucu
    görmeli, istatistik satırı eksik kalmak daha az kötü."""
    try:
        w = result.get("winner")
        win_uid = (row["p1_user_id"] if w == "a"
                   else row["p2_user_id"] if w == "b" else None)
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO football_h2h_results "
                "(room_code, p1_user_id, p2_user_id, winner_user_id, decided_by) "
                "VALUES (?,?,?,?,?)",
                (row["room_code"], row["p1_user_id"], row["p2_user_id"], win_uid,
                 result.get("decidedBy")))
    except Exception as e:                                     # pragma: no cover
        print(f"[h2h] sonuç kaydedilemedi {row['room_code']}: {e}", flush=True)


def _h2h_record(uid: int) -> dict:
    """{wins, losses, played}. Beraberlik yok: eleme penaltıyla da olsa kazanan var."""
    with get_conn() as conn:
        played = conn.execute(
            "SELECT COUNT(*) FROM football_h2h_results WHERE p1_user_id=? OR p2_user_id=?",
            (uid, uid)).fetchone()[0]
        wins = conn.execute(
            "SELECT COUNT(*) FROM football_h2h_results WHERE winner_user_id=?",
            (uid,)).fetchone()[0]
    return {"wins": wins, "losses": played - wins, "played": played}


def _h2h_public(row, uid: int) -> dict:
    """Odanın dışa açık hâli. RAKİBİN KADROSU, eşleşme çözülene kadar GİZLİ —
    yoksa ikinci oyuncu birincininkine bakarak kurar."""
    resolved = row["status"] == "resolved"
    me = "p1" if uid == row["p1_user_id"] else ("p2" if uid == row["p2_user_id"] else None)
    p1n, p2n = _h2h_name(row, "p1"), _h2h_name(row, "p2")
    out = {
        "room_code": row["room_code"], "mode": row["mode"],
        "status": row["status"], "season": row["season"],
        "you": me,
        "p1_name": p1n, "p2_name": p2n,
        "p1_ready": bool(row["p1_squad_json"]),
        "p2_ready": bool(row["p2_squad_json"]),
        # İki koltuk da dolu mu? Karşı taraftan bağımsız, simetrik: host için
        # "misafir geldi", misafir için hep true. Arayüz oda lobisinden draft'a
        # geçişi buna bağlıyor — önceden p2_name'e bakıyordu ve join onu hiç
        # yazmadığı için kimse draft'a geçemiyordu.
        "opponent_joined": bool(row["p1_user_id"] and row["p2_user_id"]),
        "length": row["length"] if "length" in row.keys() else "xi",
        "counters": bool(row["counters"]) if "counters" in row.keys() else False,
        # Ortak biçim (basketbol odasının usernames haritasıyla aynı bilgi).
        "players": [
            {"seat": i, "user_id": row[f"p{i}_user_id"], "username": n}
            for i, n in ((1, p1n), (2, p2n)) if row[f"p{i}_user_id"]
        ],
    }
    if me:
        mine = row[me + "_squad_json"]
        out["your_squad"] = json.loads(mine)["players"] if mine else None
    if resolved and row["result_json"]:
        out["result"] = json.loads(row["result_json"])
    return out


@app.post("/api/football/h2h/room")
def create_h2h_room(body: H2HCreateBody, user=Depends(get_current_user)):
    if body.mode not in _H2H_MODES:
        raise HTTPException(400, "Invalid mode: " + str(body.mode))
    if body.length not in ("xi", "squad"):
        raise HTTPException(400, "Invalid draft length: " + str(body.length))
    season = body.season or _football_default_season()
    for _ in range(6):
        code = _h2h_code()
        try:
            with get_conn() as conn:
                conn.execute(
                    "INSERT INTO football_h2h_rooms "
                    "(room_code, mode, status, season, p1_user_id, p1_name, length, counters) "
                    "VALUES (?,?,'waiting',?,?,?,?,?)",
                    (code, body.mode, season, int(user["sub"]),
                     (body.name or "").strip()[:40]
                     or _h2h_username(user["sub"]), body.length, int(bool(body.counters))))
            return {"room_code": code, "season": season, "mode": body.mode}
        except Exception as e:
            if "UNIQUE" not in str(e):
                raise HTTPException(500, "Could not create the room")
    raise HTTPException(500, "Could not generate a room code")


@app.post("/api/football/h2h/room/{code}/join")
def join_h2h_room(code: str, user=Depends(get_current_user)):
    uid = int(user["sub"])
    row = _h2h_row(code)
    if not row:
        raise HTTPException(404, "Room not found")
    if row["p1_user_id"] == uid or row["p2_user_id"] == uid:
        return _h2h_public(row, uid)          # zaten içeride
    if row["status"] in ("abandoned", "resolved"):
        # Terk edilmiş odaya girmek, kimsenin gelmeyeceği bir lobiye girmek.
        raise HTTPException(409, "This room is closed")
    if row["p2_user_id"]:
        raise HTTPException(409, "Room is full")
    with get_conn() as conn:
        # p2_name: misafirin adı da yazılıyor — önceden yalnız p2_user_id
        # yazılıyordu, host'un yoklaması misafirin adını hep boş görüyordu.
        cur = conn.execute(
            "UPDATE football_h2h_rooms "
            "SET p2_user_id=?, p2_name=?, status='building', updated_at=datetime('now') "
            "WHERE room_code=? AND p2_user_id IS NULL", (uid, _h2h_username(uid), code))
    if not cur.rowcount:
        # İki kişi aynı anda katıldı, öbürü kazandı.
        raise HTTPException(409, "Room is full")
    return _h2h_public(_h2h_row(code), uid)


@app.post("/api/football/h2h/room/{code}/squad")
def submit_h2h_squad(code: str, body: H2HSquadBody, user=Depends(get_current_user)):
    uid = int(user["sub"])
    row = _h2h_row(code)
    if not row:
        raise HTTPException(404, "Room not found")
    if uid not in (row["p1_user_id"], row["p2_user_id"]):
        raise HTTPException(403, "You are not in this room")
    if row["flow"] == "challenge":
        raise HTTPException(409, "A challenge is played over the live draft")
    if row["status"] == "resolved":
        raise HTTPException(409, "This tie has already been played")
    if len(body.entries) != _XI_SIZE:
        raise HTTPException(400, "Send exactly " + str(_XI_SIZE) + " players")

    side = _score_squad(body.entries, row["season"])
    if not side:
        raise HTTPException(400, "Could not score that squad")

    # Kadro kurallara uyuyor mu? Skorlama oyuncuları zaten yükledi (side
    # ["players"]), pozisyonları oradan okuyup diziliş/slot/kaleci kuralını
    # doğruluyoruz. Skorlamadan SONRA olması önemli değil — kayıt aşağıda,
    # burada patlarsa hiçbir şey yazılmıyor.
    rules = _draft_rules()
    by_id = {int(p["PLAYER_ID"]): p for p in side["players"] if p.get("PLAYER_ID") is not None}
    try:
        check = rules.validate_xi(body.entries, body.shape, by_id)
    except rules.InvalidXI as e:
        raise HTTPException(400, str(e))

    # Pozisyon cezası artık burada da uygulanıyor — headToHead.buildSide ile
    # aynı formül: clamp(ortalama − ceza). Öncesinde sunucu slotları hiç
    # bilmediği için cezayı uygulayamıyordu, yani kalecisini sağ bekte oynatan
    # bir XI Same Screen'de cezalanıp odada cezasız kalıyordu.
    quality = float(max(0.25, min(0.95, side["quality_raw"] - check["position_penalty"])))

    slot = "p1" if uid == row["p1_user_id"] else "p2"
    payload = json.dumps({"entries": body.entries,
                          "shape": check["shape"],
                          "position_penalty": check["position_penalty"],
                          "side": {"quality": quality,
                                   "chemistry": side["chemistry"]},
                          "players": side["players"]}, ensure_ascii=False)
    with get_conn() as conn:
        conn.execute("UPDATE football_h2h_rooms SET " + slot + "_squad_json=?, "
                     + slot + "_name=COALESCE(?," + slot + "_name), "
                     "updated_at=datetime('now') WHERE room_code=?",
                     (payload, (body.name or "").strip()[:40] or None, code))

    row = _h2h_row(code)
    if row["p1_squad_json"] and row["p2_squad_json"] and row["status"] != "resolved":
        result = _resolve_h2h(row)
        _record_h2h_result(row, result)
        with get_conn() as conn:
            conn.execute("UPDATE football_h2h_rooms "
                         "SET result_json=?, status='resolved', "
                         "updated_at=datetime('now') WHERE room_code=?",
                         (json.dumps(result, ensure_ascii=False), code))
        row = _h2h_row(code)
    return _h2h_public(row, uid)


@app.get("/api/football/h2h/room/{code}")
def get_h2h_room(code: str, user=Depends(get_current_user)):
    row = _h2h_row(code)
    if not row:
        raise HTTPException(404, "Room not found")
    return _h2h_public(row, int(user["sub"]))


# ── Gerçek sezon: fikstür + gerçekte olan ─────────────────────────────────────
# "Rewrite History" için: bir kulübün GERÇEK maç takvimi (rakip, ev/deplasman)
# ve o maçların GERÇEK sonucu. Kullanıcı o kulübün yerine kendi XI'ini koyup
# aynı takvimi oynatıyor; karşılaştırma referansı gerçekte olan.
#
# real_xi zaten maç bazında: her satır bir (maç, takım) ve iki tarafı da var.
# Ayrı bir fikstür kaynağına gerek yok, aynı tablodan çıkarıyoruz.

@lru_cache(maxsize=8)
def _real_seasons_index(season: str) -> dict:
    """(lig, takım) -> {fikstür, gerçek rekor}."""
    df = _load_football_real_xi(season)
    df = df[df["known_players"] >= 9]
    # Rakibi bul: aynı match_id'nin öbür satırı
    two = df.groupby("match_id").filter(lambda g: len(g) == 2).copy()
    two = two.sort_values(["match_id", "team"])
    two["opponent"] = two.groupby("match_id")["team"].transform(lambda s: s[::-1].values)
    two["opp_quality"] = two.groupby("match_id")["avg_quality"].transform(
        lambda s: s[::-1].values)

    out: dict = {}
    for (lg, team), g in two.groupby(["league", "team"]):
        g = g.sort_values("match_id")
        fixtures = [{
            "opponent": r.opponent,
            "home": bool(r.is_home) if "is_home" in two.columns else None,
            "opp_quality": round(float(r.opp_quality), 4),
            "real_gf": int(r.goals_for), "real_ga": int(r.goals_against),
        } for r in g.itertuples()]
        w = sum(1 for f in fixtures if f["real_gf"] > f["real_ga"])
        d_ = sum(1 for f in fixtures if f["real_gf"] == f["real_ga"])
        out[f"{lg}|{team}"] = {
            "league": lg, "team": team, "season": season,
            "matches": len(fixtures),
            "real": {"w": w, "d": d_, "l": len(fixtures) - w - d_,
                     "pts": w * 3 + d_,
                     "gf": sum(f["real_gf"] for f in fixtures),
                     "ga": sum(f["real_ga"] for f in fixtures)},
            "quality": round(float(g.avg_quality.mean()), 4),
            "chemistry": round(float(g.chemistry.mean()), 4),
            "fixtures": fixtures,
        }
    return out


@app.get("/api/football/real-season")
def get_football_real_season(season: Optional[str] = Query(None),
                             league: Optional[str] = Query(None),
                             team: Optional[str] = Query(None),
                             full: bool = Query(False)):
    seasons = _football_seasons()
    if not seasons:
        return {"available": False}
    season = season or seasons[0]
    try:
        idx = _real_seasons_index(season)
    except FileNotFoundError:
        return {"available": False, "season": season}

    if team:
        hit = [v for k, v in idx.items()
               if v["team"] == team and (not league or v["league"] == league)]
        if not hit:
            return {"available": False, "season": season, "reason": "team not found"}
        return {"available": True, **hit[0]}

    # Liste modu: fikstür taşımadan sadece kulüpler (yanıt küçük kalsın).
    # full=1 ise fikstürler de gelir — tüm ligi yeniden oynatmak için gerekli
    # ve bir lig için ~50 KB, tek çağrıda taşınabilir.
    keys = ("league", "team", "matches", "quality", "chemistry")
    clubs = []
    for v in idx.values():
        if league and v["league"] != league:
            continue
        row = {k: v[k] for k in keys} | {"real": v["real"]}
        if full:
            row["fixtures"] = v["fixtures"]
        clubs.append(row)
    clubs.sort(key=lambda c: -c["real"]["pts"])
    return {"available": True, "season": season, "seasons": seasons, "clubs": clubs}


@app.get("/api/football/sim-setup")
def get_football_sim_setup(season: Optional[str] = Query(None),
                           league: Optional[str] = Query(None)):
    """Sezon simülasyonu için gol modeli katsayıları + rakip kulüp güçleri."""
    seasons = _football_seasons()
    if not seasons:
        return {"available": False}
    season = season or seasons[0]
    try:
        coeffs = _sim_coeffs()
        clubs = _club_strength(season)
    except FileNotFoundError as e:
        return {"available": False, "season": season, "reason": Path(e.args[0]).name}
    if league:
        clubs = [c for c in clubs if c["league"] == league]
    return {
        "available": bool(clubs),
        "season": season,
        "seasons": seasons,
        "leagues": sorted({c["league"] for c in _club_strength(season)}),
        "coeffs": coeffs,
        "clubs": clubs,
    }


@app.get("/api/football/meta")
def get_football_meta(season: Optional[str] = Query(None)):
    """Sayfa açılışı: sezonlar, ligler, takımlar, faz başına arketip listesi."""
    seasons = _football_seasons()
    if not seasons:
        return {"available": False}
    season = season or seasons[0]
    try:
        df = _load_football_scores(season)
    except FileNotFoundError:
        return {"available": False, "seasons": seasons}

    archs = {ph: sorted(g["primary_arch"].dropna().unique().tolist())
             for ph, g in df.groupby("PHASE")}
    by = (df.groupby(["LEAGUE", "PHASE"]).size()
            .rename("n").reset_index().to_dict("records"))
    return {
        "available": True,
        "season": season,
        "seasons": seasons,
        "leagues": sorted(df["LEAGUE"].dropna().unique().tolist()),
        "teams": sorted(df["TEAM"].dropna().unique().tolist()),
        "archetypes": archs,
        "players": int(df["PLAYER_ID"].nunique()),
        "rows": int(len(df)),
        "min_minutes": int(df["MINUTES_TOTAL"].min()) if len(df) else None,
        "by_league_phase": by,
        "phase_labels": FOOTBALL_PHASE_LABELS,
    }


# ── Futbol arketip sözlüğü geri bildirimi ─────────────────────────────────────
# Basketboldaki /api/corrections'tan ayrı: orada bir OYUNCUnun etiketi
# düzeltiliyor, burada sözlüğün kendisi (isim / eksik arketip) tartışılıyor.
# Futbol tarafı henüz oyuncu verisi olmadan geliştirme aşamasında.

FOOTBALL_PHASES = {"gk", "def", "mid", "fwd"}
FOOTBALL_FEEDBACK_KINDS = {"rename", "add", "other"}

class FootballFeedbackBody(BaseModel):
    phase: str
    kind: str = "other"
    archetype: str | None = None     # 'rename' ise mevcut arketip adı
    suggestion: str
    note: str | None = None

@app.post("/api/football/archetype-feedback")
def submit_football_feedback(body: FootballFeedbackBody, user=Depends(get_current_user)):
    if body.phase not in FOOTBALL_PHASES:
        raise HTTPException(400, "Invalid phase")
    if body.kind not in FOOTBALL_FEEDBACK_KINDS:
        raise HTTPException(400, "Invalid feedback type")
    suggestion = (body.suggestion or "").strip()
    if not 2 <= len(suggestion) <= 120:
        raise HTTPException(400, "Suggestion must be between 2 and 120 characters")
    note = (body.note or "").strip()[:600] or None
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO football_archetype_feedback
               (user_id, phase, kind, archetype, suggestion, note)
               VALUES (?,?,?,?,?,?)""",
            (int(user["sub"]), body.phase, body.kind,
             (body.archetype or None), suggestion, note),
        )
    return {"ok": True}

@app.get("/api/admin/football-feedback")
def admin_list_football_feedback(status: str = "pending", user=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT f.*, u.username
               FROM football_archetype_feedback f LEFT JOIN users u ON f.user_id = u.id
               WHERE f.status = ? ORDER BY f.created_at DESC""",
            (status,),
        ).fetchall()
    return {"feedback": [dict(r) for r in rows]}


# ── Tag Corrections ───────────────────────────────────────────────────────────

VALID_ARCHES = {"Engine","Ecosystem","Hub","Connector","Creator","Anchor",
                "Spacer","Finisher","Force","Initiator","Stopper","Rim Runner"}

@app.post("/api/corrections")
def submit_correction(body: CorrectionBody, user=Depends(get_current_user)):
    if body.suggested_arch not in VALID_ARCHES:
        raise HTTPException(400, "Invalid archetype")
    if body.current_arch == body.suggested_arch:
        raise HTTPException(400, "Same archetype")
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO tag_corrections
               (user_id, player_name, season, current_arch, suggested_arch, note)
               VALUES (?,?,?,?,?,?)""",
            (int(user["sub"]), body.player_name, body.season,
             body.current_arch, body.suggested_arch, body.note or None),
        )
    return {"ok": True}

@app.get("/api/admin/corrections")
def admin_list_corrections(status: str = "pending", user=Depends(require_admin)):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT tc.*, u.username
               FROM tag_corrections tc LEFT JOIN users u ON tc.user_id = u.id
               WHERE tc.status = ? ORDER BY tc.created_at DESC""",
            (status,),
        ).fetchall()
    return {"corrections": [dict(r) for r in rows]}

@app.patch("/api/admin/corrections/{correction_id}")
def patch_correction(correction_id: int, body: PatchCorrectionBody,
                     user=Depends(require_admin)):
    if body.status not in ("approved", "rejected", "pending"):
        raise HTTPException(400, "Invalid status")
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM tag_corrections WHERE id=?",
                           (correction_id,)).fetchone()
        if not row:
            raise HTTPException(404)
        conn.execute("UPDATE tag_corrections SET status=? WHERE id=?",
                     (body.status, correction_id))
    return {"ok": True}

@app.post("/api/admin/apply-corrections")
def apply_corrections(user=Depends(require_admin)):
    import threading, json as _json
    overrides_path = ROOT / "data" / "arch_overrides.json"
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT player_name, season, suggested_arch FROM tag_corrections WHERE status='approved'"
        ).fetchall()
    if not rows:
        return {"ok": True, "applied": 0}
    # Build override dict: {player_name: {season: arch}}
    overrides: dict = {}
    if overrides_path.exists():
        try:
            overrides = _json.loads(overrides_path.read_text())
        except Exception:
            overrides = {}
    for r in rows:
        overrides.setdefault(r["player_name"], {})[r["season"]] = r["suggested_arch"]
    overrides_path.write_text(_json.dumps(overrides, ensure_ascii=False, indent=2))
    # Rebuild scores in background
    # Skorları yeniden üret: güncel sezonun işi (overrides build_score_table'da
    # uygulanır). Eskiden build_score_table("2025-26") çağrılıyor ama sonucu
    # hiçbir yere yazılmıyordu — düzeltmeler siteye hiç yansımıyordu.
    from .nba_season_sync import start_now as _season_start_now
    _season_start_now()
    return {"ok": True, "applied": len(rows)}


# ── Manual Refresh ───────────────────────────────────────────────────────────

@app.post("/api/admin/trigger-refresh")
def trigger_refresh(user=Depends(require_admin)):
    """Güncel NBA sezonunu hemen yeniden üret (api/nba_season_sync.py). Sonuç
    /api/rankit/sync-health'te 'nba_season' satırında görünür (~5-15 dk)."""
    from .nba_season_sync import start_now, season_for
    from datetime import datetime as _dt, timezone as _tz
    season = season_for(_dt.now(_tz.utc))
    if season is None:
        return {"ok": False, "reason": "NBA off-season (July-September)"}
    if not start_now():
        return {"ok": False, "reason": "already running"}
    logging.warning("ADMIN AUDIT: user %s started an NBA season build (%s)", user["sub"], season)
    return {"ok": True, "season": season, "started_at": _dt.now(_tz.utc).isoformat()}

@app.get("/api/admin/data-sources")
def get_data_sources(user=Depends(require_admin)):
    """Admin › Data (handoff 15a) için kaynak listesi. Kaynak başına ayrı bir
    çalışma kaydı YOK — yalnızca NBA güncel sezonu trigger-refresh hattıyla
    yenileniyor, diğerleri elle koşulan fetch_*.py betikleri. Bu yüzden
    uydurmak yerine her kaynağın cache dosyalarının gerçek değişiklik zamanı
    ve dosya sayısı döner (parquet okunmaz, ucuz)."""
    from datetime import datetime as _dt, timezone as _tz
    sources = [
        ("nba", "NBA · current season", f"{season_data.current_season()}__player_scores.parquet", "Scores used across the site", "trigger-refresh"),
        ("nba_raw", "NBA · B-Ref positions + real BPM", f"{season_data.current_season()}__merged_bref.parquet", "stats.nba.com via nba_api + Basketball-Reference", "trigger-refresh"),
        ("history", "NBA · historical seasons", "*__hist_merged.parquet", "Every season since 1983-84", "src/fetch_historical.py"),
        ("bref", "Basketball-Reference BPM", "*__bref_advanced.parquet", "Real BPM for NBA seasons", "src/fetch_bref.py"),
        ("gleague", "G League", "gleague__*__player_scores.parquet", "Scores + prospect grades", "src/fetch_gleague.py"),
        ("ncaa", "NCAA Division I", "ncaa__*__player_scores.parquet", "Torvik, with strength of schedule", "src/fetch_ncaa.py"),
        ("euroleague", "EuroLeague", "euroleague__*__player_scores.parquet", "euroleague-api", "src/fetch_euroleague.py"),
        ("football", "Football · five leagues", "football__*__scores.parquet", "FotMob match data", "src/football/fetch_fotmob.py"),
    ]
    out = []
    for key, name, pattern, desc, how in sources:
        files = [p for d in season_data.dirs() if d.is_dir() for p in d.glob(pattern) if p.is_file()]
        latest = max((p.stat().st_mtime for p in files), default=None)
        out.append({
            "key": key, "name": name, "desc": desc, "how": how, "files": len(files),
            "updated_at": _dt.fromtimestamp(latest, _tz.utc).isoformat() if latest else None,
        })
    return {"sources": out}


@app.get("/api/admin/refresh-status")
def get_refresh_status(user=Depends(require_admin)):
    import sys as _sys
    _scripts = ROOT / "scripts"
    if str(_scripts) not in _sys.path:
        _sys.path.insert(0, str(_scripts))
    from refresh import read_status, is_running
    status = read_status()
    status["running"] = is_running()
    return status


# ─── Frontend statik dosyaları (build sonrası) ────────────────────────────────

# Güvenlik açığı bildirmek isteyenler için standart adres (RFC 9116). Expires
# bir yıl ileride; yenilemek için tarihi güncellemek yeterli.
@app.get("/.well-known/security.txt", include_in_schema=False)
def security_txt():
    return PlainTextResponse(
        "Contact: mailto:info@primaryarch.net\n"
        "Expires: 2027-09-26T00:00:00.000Z\n"
        "Preferred-Languages: en, tr\n"
        "Canonical: https://primaryarch.net/.well-known/security.txt\n"
    )


frontend_dist = ROOT / "frontend" / "dist"


def _spa_file(dist: Path, full_path: str) -> Path:
    """İstenen yol dist'in İÇİNDE gerçek bir dosyaysa onu, değilse index.html.

    Önceden `dist / full_path` doğrudan sunuluyordu: "/..%2F..%2Fdata%2Fapp.db"
    (uvicorn %2F'yi çözer) ya da "//etc/hostname" (mutlak yol birleştirmede
    dist'i siler) ile sunucudaki HER dosya okunabiliyordu — kullanıcı DB'si
    dahil. Yol çözülüp (symlink ve .. dahil) dist altında kaldığı doğrulanıyor.
    """
    index = dist / "index.html"
    try:
        root = dist.resolve()
        candidate = (dist / full_path.lstrip("/")).resolve()
    except (OSError, ValueError):
        return index
    if candidate != root and candidate.is_relative_to(root) and candidate.is_file():
        return candidate
    return index


if frontend_dist.exists():
    # Catch-all: React Router path'lerini index.html'e yönlendir (SPA routing)
    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        return FileResponse(str(_spa_file(frontend_dist, full_path)))

    # assets/ AYRICA kontrol ediliyor: `vite build` işe başlarken dist'i
    # boşaltıyor, o aralıkta API açılırsa StaticFiles "directory does not
    # exist" diye AÇILIŞTA patlıyor ve süreç hiç ayağa kalkmıyor. dist'in
    # kendisinin var olması, içinin dolu olduğu anlamına gelmiyor.
    if (frontend_dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="assets")
    else:
        print("[startup] frontend/dist/assets yok — statik varlıklar sunulmuyor "
              "(derleme sürüyor olabilir; API yine de çalışıyor)", flush=True)


# ─── Prod entrypoint ─────────────────────────────────────────────────────────
# PORT'u shell'e bırakmayız: Python env'den kendisi okur (Railway/Render güvenli).
# `python -m api.main` ile çalışır; shell/exec form farkı, $PORT genişlemesi derdi yok.
if __name__ == "__main__":
    import os
    import uvicorn

    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        workers=int(os.environ.get("WEB_CONCURRENCY", "1")),  # 512MB'de 1 worker
        # İstemciden gelen tek WebSocket mesajı en çok 256 KB (varsayılan 16 MB:
        # birkaç bağlantıyla belleği doldurmak mümkündü). Oyun/sohbet mesajları
        # birkaç KB.
        ws_max_size=262_144,
    )
