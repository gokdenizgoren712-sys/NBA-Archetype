"""NBA sezon verisinin TEK adresi: hangi sezon güncel, dosya nerede.

Neden
-----
"2025-26" api/main.py'de ~80 yerde, frontend'de 15 dosyada sabit yazılıydı.
2026-27 başladığında site eski sezonda kaldı: oyuncu kartları, sezon listesi,
oyunlar hep 2025-26'yı gösterdi (2026-12, sahibin bildirimi).

Kurallar
--------
* Güncel sezon = `{sezon}__player_scores.parquet` dosyası OLAN en yeni sezon.
  Yeni sezonun verisi üretilince site kendiliğinden ona geçer; veri yoksa
  bir önceki sezonda kalır (boş sayfa yerine).
* Dosyalar iki yerde aranır, önce volume:
    1. SEASON_DATA_DIR (yoksa DB_PATH'in klasörü / "season_data") — Railway
       volume'u. Sunucuda üretilen sezon verisi (api/nba_season_sync.py)
       buraya yazılır; deploy'lar arasında korunur.
    2. Repo'daki data/ (DATA_DIR) — commit'lenmiş, imaja gömülü parquet'ler.
* Lineup/affinity/duo dosyaları sezonla birlikte DEĞİŞMEZ: LINEUP_SEASON.
  Ampirik affinity matrisi bilinçli olarak 2025-26 NBA lineup verisinden
  (CLAUDE.md, config/roles.py docstring'i) — yeni sezonun lineup verisi
  üretilene kadar o dosyalar 2025-26'dan okunur.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from .db import DB_PATH

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DATA_DIR", str(ROOT / "data")))
SEASON_DIR = Path(os.environ.get("SEASON_DATA_DIR") or (DB_PATH.parent / "season_data"))

# Lineup/affinity/duo/takım sıralaması dosyalarının sezonu (yukarıdaki not).
LINEUP_SEASON = "2025-26"
# Hiç skor dosyası bulunamazsa (temiz kurulum, testler) varsayılan.
FALLBACK_SEASON = "2025-26"

_SCORES_RE = re.compile(r"^(\d{4}-\d{2})__player_scores\.parquet$")
_CACHE_SECONDS = 30
_cache: tuple[float, str | None] = (0.0, None)


def dirs() -> list[Path]:
    """Arama sırası: önce volume, sonra repo. Aynı klasörse bir kez."""
    out = []
    for d in (SEASON_DIR, DATA):
        if d not in out:
            out.append(d)
    return out


def path(name: str) -> Path:
    """`name` dosyasının okunacağı yer. Hiçbir yerde yoksa repo yolu döner
    (çağıran `.exists()` ile kontrol eder; eski davranışla aynı)."""
    for d in dirs():
        p = d / name
        if p.exists():
            return p
    return DATA / name


def season_file(season: str, kind: str) -> Path:
    """`{season}__{kind}.parquet` için path()."""
    return path(f"{season}__{kind}.parquet")


def scored_seasons() -> list[str]:
    """player_scores dosyası olan NBA sezonları, en yeniden eskiye."""
    found = set()
    for d in dirs():
        if not d.is_dir():
            continue
        for p in d.iterdir():
            m = _SCORES_RE.match(p.name)
            if m:
                found.add(m.group(1))
    return sorted(found, reverse=True)


def current_season() -> str:
    """Güncel NBA sezonu. Dizin taraması ucuz ama her istekte yapılmasın diye
    kısa süre önbellekte tutulur; sezon üretim işi bitince invalidate() çağırır."""
    global _cache
    now = time.monotonic()
    if _cache[1] is not None and now - _cache[0] < _CACHE_SECONDS:
        return _cache[1]
    seasons = scored_seasons()
    value = seasons[0] if seasons else FALLBACK_SEASON
    _cache = (now, value)
    return value


def invalidate() -> None:
    global _cache
    _cache = (0.0, None)
