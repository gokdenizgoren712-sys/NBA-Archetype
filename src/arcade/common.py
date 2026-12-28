# -*- coding: utf-8 -*-
"""Games ortak yardımcıları: günlük anahtar, tohumlu rastgelelik, paylaşım adresi.

Günlük bulmaca herkes için aynı olmalı: gün anahtarı Europe/Istanbul tarihi (YYYY-MM-DD), seçimler
`hash(oyun + gün + ...)` ile belirlenir. Python'un yerleşik hash()'i süreçler arasında değişir
(PYTHONHASHSEED); bu yüzden SHA-256 kullanılır — aynı girdi her sunucuda aynı bulmacayı verir.
"""

from __future__ import annotations

import hashlib
import random
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ISTANBUL = ZoneInfo("Europe/Istanbul")
SITE = "primaryarch.net"
_SEED_RE = re.compile(r"^[a-z0-9]{6,24}$")


def day_key(now: datetime | None = None) -> str:
    """Bugünün anahtarı (Europe/Istanbul). `now` verilirse (UTC dahil) o anın İstanbul tarihi."""
    n = now.astimezone(ISTANBUL) if now is not None and now.tzinfo else (now or datetime.now(ISTANBUL))
    return n.strftime("%Y-%m-%d")


def yesterday_key(now: datetime | None = None) -> str:
    n = (now.astimezone(ISTANBUL) if now is not None and now.tzinfo else (now or datetime.now(ISTANBUL)))
    return (n - timedelta(days=1)).strftime("%Y-%m-%d")


def valid_seed(seed: str | None) -> bool:
    return bool(seed) and bool(_SEED_RE.match(seed))


def rng(*parts) -> random.Random:
    """Girdiden deterministik rastgele üreteç (süreçler / makineler arası aynı)."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def share_url(game_path: str) -> str:
    return f"{SITE}/basketball/game/{game_path}"
