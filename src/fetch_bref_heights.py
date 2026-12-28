# -*- coding: utf-8 -*-
"""Basketball-Reference oyuncu dizininden (/players/{harf}/) boy/kilo/kariyer yılları — TARİHSEL oyuncular için boy kaynağı.

Neden: sezon dosyalarındaki PLAYER_HEIGHT_INCHES yalnız 2013-14+ (nba_api bio). Daily Player'ın "Height" ipucu eski sezonlarda
"no data" kalıyordu; boy oyuncuya özgü sabit bir değer olduğu için B-Ref dizini yeterli.
Çıktı: data/bref_player_heights.parquet (name, fold, from_year, to_year, pos, height_in, weight, born, college).
B-Ref robots.txt Crawl-delay 3 → harf başına bir istek (~25 sayfa), bir kez çalıştırılır; sonuç depoya girer.

Kullanım:  python src/fetch_bref_heights.py            (var olan dosya varsa atlar)
           python src/fetch_bref_heights.py --force
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = Path(os.environ.get("NBA_DATA_DIR") or ROOT / "data")
OUT = DATA / "bref_player_heights.parquet"
CRAWL_DELAY = 3
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
           "Accept-Language": "en-US,en;q=0.9"}
LETTERS = "abcdefghijklmnopqrstuvwyz"          # B-Ref'te 'x' sayfası yok


def parse_height(txt: str) -> float | None:
    m = re.fullmatch(r"\s*(\d)-(\d{1,2})\s*", txt or "")
    return float(int(m.group(1)) * 12 + int(m.group(2))) if m else None


def parse_index(html: str) -> list[dict]:
    t = BeautifulSoup(html, "html.parser").find("table", id="players")
    if t is None or t.find("tbody") is None:
        return []
    rows = []
    for tr in t.find("tbody").find_all("tr"):
        c = [x.get_text(" ", strip=True) for x in tr.find_all(["th", "td"])]
        if len(c) < 5 or not c[1].isdigit() or not c[2].isdigit():
            continue
        rows.append({"name": c[0].rstrip("*").strip(), "from_year": int(c[1]), "to_year": int(c[2]), "pos": c[3],
                     "height_in": parse_height(c[4]), "weight": float(c[5]) if len(c) > 5 and c[5].replace(".", "").isdigit() else None,
                     "born": c[6] if len(c) > 6 else None, "college": c[7] if len(c) > 7 else None})
    return rows


def fetch(force: bool = False) -> pd.DataFrame:
    if OUT.exists() and not force:
        return pd.read_parquet(OUT)
    from src.arcade.daily_player import fold
    rows: list[dict] = []
    s = requests.Session()
    s.headers.update(HEADERS)
    for i, ch in enumerate(LETTERS):
        if i:
            time.sleep(CRAWL_DELAY)
        r = s.get(f"https://www.basketball-reference.com/players/{ch}/", timeout=30)
        r.raise_for_status()
        part = parse_index(r.text)
        print(f"  {ch}: {len(part)} oyuncu", flush=True)
        rows += part
    df = pd.DataFrame(rows)
    df = df[df["to_year"] >= 1984].copy()                     # projedeki en eski sezon 1983-84
    df["fold"] = df["name"].map(fold)
    df.to_parquet(OUT, index=False)
    return df


if __name__ == "__main__":
    d = fetch(force="--force" in sys.argv)
    print(f"{len(d)} oyuncu, boyu olan {int(d['height_in'].notna().sum())} → {OUT}")
