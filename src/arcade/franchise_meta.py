# -*- coding: utf-8 -*-
"""Franchise R3 — meta ağaç "Front Office", koçlar, dönem (era) modları, günlük tohum (saf mantık; DB/HTTP yok).

Kilitler SEÇENEK açar, STATÜ ARTIRMAZ: aynı kartlar aynı statüyle başlar. Koç etkisi YAN DEĞİŞİMDİR (toplam sıfır): OFF GURU starter off +%3 / dfn −%3,
DEF GURU tersi, diğerleri nötr. Koç havuzu frontend/src/game/coaches.js verisinden taşındı (ad, OFF/DEF notu, guru etiketi).
"""

from __future__ import annotations

import hashlib
import hmac
import re

COACH_SHIFT = 0.03                 # guru koçun off/dfn kayması (toplam sıfır: biri +, diğeri −)
META_DIV = 100                     # meta puan = koşu skoru / 100 (yuvarlanır)
# (ad, OFF notu, DEF notu, guru etiketi)
COACHES = (
    ("Phil Jackson", "A", "A", None),
    ("Gregg Popovich", "A", "A", None),
    ("Pat Riley", "A", "A-", None),
    ("Steve Kerr", "A+", "B+", "OFF GURU"),
    ("Erik Spoelstra", "B+", "A", None),
    ("Chuck Daly", "B", "A", "DEF GURU"),
    ("Rudy Tomjanovich", "A-", "B", None),
    ("K.C. Jones", "B", "A-", None),
    ("Rick Carlisle", "A-", "B+", None),
    ("Doc Rivers", "B", "B+", None),
    ("Nick Nurse", "B+", "A-", "DEF GURU"),
    ("Mike Budenholzer", "A-", "A-", None),
    ("Tyronn Lue", "A-", "B", None),
    ("Frank Vogel", "C+", "A", "DEF GURU"),
    ("Michael Malone", "B+", "B+", None),
    ("Joe Mazzulla", "A", "B+", None),
    ("Mark Daigneault", "A-", "A-", None),
    ("Larry Brown", "B", "A", "DEF GURU"),
    ("Lenny Wilkens", "B+", "B", None),
    ("Billy Cunningham", "B+", "A-", None),
    ("Paul Westhead", "A", "F", "OFF GURU"),
    ("Bill Fitch", "B", "B+", None),
    ("Mike D'Antoni", "A+", "D", "OFF GURU"),
    ("Tom Thibodeau", "C", "A+", "DEF GURU"),
    ("Don Nelson", "A", "C-", "OFF GURU"),
    ("Jerry Sloan", "B+", "A-", None),
    ("George Karl", "A-", "B-", None),
    ("Jeff Van Gundy", "C", "A", "DEF GURU"),
    ("Stan Van Gundy", "B+", "A-", None),
    ("Rick Adelman", "A-", "B-", "OFF GURU"),
    ("Brad Stevens", "B+", "B+", None),
    ("Quin Snyder", "B+", "B", None),
    ("Kenny Atkinson", "A-", "B+", None),
    ("Ime Udoka", "B", "A-", None),
    ("Mike Fratello", "C+", "A-", "DEF GURU"),
    ("Flip Saunders", "B+", "C+", None),
    ("Jason Kidd", "B", "B+", None),
    ("Billy Donovan", "B", "B+", None),
    ("Mike Brown", "C+", "A-", None),
    ("Terry Stotts", "B+", "C+", None),
)
ERAS = {"80s": (1980, 1989), "90s": (1990, 1999), "00s": (2000, 2009), "10s": (2010, 2019)}   # sezon BAŞLANGIÇ yılı aralığı
# Kilit kataloğu: anahtar → meta puan bedeli (ayar: ortalama koşu ~1500 skor ≈ 15 puan; ilk kilit 2–3 koşuda açılır)
UNLOCKS = {"coach": 3, "scout4": 5, "era-80s": 4, "era-90s": 4, "era-00s": 4, "era-10s": 4, "capped": 6}
MODES = ("campaign", "daily", "era-80s", "era-90s", "era-00s", "era-10s", "capped")


def coach_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


COACH_BY_ID = {coach_id(c[0]): {"id": coach_id(c[0]), "name": c[0], "off": c[1], "def": c[2], "tag": c[3]} for c in COACHES}


def coach_mult(cid):
    """(off çarpanı, dfn çarpanı): OFF GURU (+s, −s), DEF GURU (−s, +s), diğer/yok (1, 1). Toplam değişim sıfır."""
    c = COACH_BY_ID.get(cid)
    if not c or not c["tag"]:
        return 1.0, 1.0
    return (1 + COACH_SHIFT, 1 - COACH_SHIFT) if c["tag"] == "OFF GURU" else (1 - COACH_SHIFT, 1 + COACH_SHIFT)


def meta_points(score: int) -> int:
    return int(round(score / META_DIV))


def era_of(mode: str):
    return mode[4:] if mode.startswith("era-") else None


def daily_seed(day: str, secret: str) -> str:
    """Günlük koşu tohumu: herkese aynı, istemci türetemez (HMAC). 16 hex."""
    return hmac.new(secret.encode(), f"franchise|{day}".encode(), hashlib.sha256).hexdigest()[:16]


def required_unlocks(mode: str, opts: dict) -> list:
    need = []
    if opts.get("coach"):
        need.append("coach")
    if opts.get("scout4"):
        need.append("scout4")
    if mode.startswith("era-"):
        need.append(mode)
    if mode == "capped":
        need.append("capped")
    return need


def normalize_opts(mode: str, opts) -> dict:
    """İstemci seçeneklerini doğrula (bilinmeyen alan atılır). Günlük modda meta kilitleri KAPALI (eşit koşul)."""
    if mode not in MODES:
        raise ValueError("Unknown mode")
    opts = opts or {}
    out = {"coach": None, "scout4": False}
    if mode == "daily":
        return out
    if opts.get("coach"):
        if opts["coach"] not in COACH_BY_ID:
            raise ValueError("Unknown coach")
        out["coach"] = opts["coach"]
    out["scout4"] = bool(opts.get("scout4"))
    return out


# ── Aynı Tohum Yarışı: imzalı + gizli jeton ──────────────────────────────────────────
import base64
import json
import os

RACE_MODES = ("campaign", "capped") + tuple(f"era-{e}" for e in ERAS)      # günlük hariç


def _keystream(secret: str, nonce: bytes, n: int) -> bytes:
    out = b""
    k = 0
    while len(out) < n:
        out += hmac.new(secret.encode(), nonce + k.to_bytes(4, "big"), hashlib.sha256).digest()
        k += 1
    return out[:n]


def race_encode(seed: str, mode: str, secret: str, nonce: bytes = None) -> str:
    """Yarış kodu: {seed, mode} HMAC akış şifresiyle GİZLENİR (tohum açık değil) ve HMAC etiketiyle İMZALANIR (sahtecilik/oynama → geçersiz).
    Seçenekler (koç/4. aday) yarışa taşınmaz: meta kilitleri o koşu için kapalı, eşit koşul."""
    if mode not in RACE_MODES:
        raise ValueError("This mode cannot be raced")
    nonce = nonce or os.urandom(8)
    pt = json.dumps({"s": seed, "m": mode}, separators=(",", ":")).encode()
    ct = bytes(a ^ b for a, b in zip(pt, _keystream(secret, nonce, len(pt))))
    tag = hmac.new(secret.encode(), b"race" + nonce + ct, hashlib.sha256).digest()[:12]
    return base64.urlsafe_b64encode(nonce + ct + tag).decode().rstrip("=")


def race_decode(code: str, secret: str):
    """(seed, mode) ya da None (bozuk/imzasız/oynanmış)."""
    try:
        raw = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
        nonce, ct, tag = raw[:8], raw[8:-12], raw[-12:]
        if not hmac.compare_digest(tag, hmac.new(secret.encode(), b"race" + nonce + ct, hashlib.sha256).digest()[:12]):
            return None
        d = json.loads(bytes(a ^ b for a, b in zip(ct, _keystream(secret, nonce, len(ct)))))
        return (d["s"], d["m"]) if d["m"] in RACE_MODES and isinstance(d["s"], str) else None
    except Exception:
        return None


def race_summary(st: dict) -> dict:
    """Karşılaştırma özeti: sezon dökümü + şampiyonluk sayısı (doğrulanmış koşudan)."""
    seasons = [{"season": h["season"], "record": h["record"], "title": h["title"], "points": h["points"], "mvp": bool(h.get("mvp_you"))} for h in st["history"]]
    return {"seasons": seasons, "titles": sum(1 for h in st["history"] if h["title"]), "mode": st.get("mode", "campaign")}
