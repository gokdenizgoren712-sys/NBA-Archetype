# -*- coding: utf-8 -*-
"""NBA draft listeleri (Basketball-Reference) — A2b prospect backtest girdisi.

Kaynak: https://www.basketball-reference.com/draft/NBA_{yıl}.html (tek tablo, tüm turlar).
Çıktı: data/draft__{yıl}.parquet — DRAFT_YEAR, PICK, ROUND, TEAM, PLAYER_NAME, COLLEGE (boş = lise/yurtdışı), YRS,
kariyer G/MP/WS/BPM/VORP. NBA sonucu (ilk 3 sezon) için sezonluk B-Ref advanced tablosu kullanılır (src/fetch_bref.py).

Rate limit: sayfalar arası 4 sn (B-Ref ~20 istek/dk sınırı), cache varsa ağa çıkılmaz.
Kullanım:  python src/fetch_draft.py [--from 2010] [--to 2021]"""
from __future__ import annotations

import argparse
import io
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SLEEP = 4.0
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; NbaArchetypeResearch/1.0; educational use only)"}


def parse_draft_html(html: str, year: int) -> pd.DataFrame:
    """Draft sayfası HTML'i → tidy DataFrame. Tur ayırıcı satırlar ve 'Player' başlık tekrarları atılır."""
    t = pd.read_html(io.StringIO(html))[0]
    t.columns = [c[1] if isinstance(c, tuple) else c for c in t.columns]
    # 'MP','PTS',... Totals/Per Game çakışması: ilk geçen toplam, ikinci per-game → sıraya göre ayır
    cols, seen = [], {}
    for c in t.columns:
        seen[c] = seen.get(c, 0) + 1
        cols.append(c if seen[c] == 1 else f"{c}_pg")
    t.columns = cols
    t = t[pd.to_numeric(t["Pk"], errors="coerce").notna()].copy()
    out = pd.DataFrame({
        "DRAFT_YEAR": year,
        "PICK": pd.to_numeric(t["Pk"]).astype(int).values,
        "TEAM": t["Tm"].astype(str).values,
        "PLAYER_NAME": t["Player"].astype(str).str.strip().values,
        "COLLEGE": t["College"].fillna("").astype(str).values,
        "YRS": pd.to_numeric(t.get("Yrs"), errors="coerce").values,
        "G": pd.to_numeric(t.get("G"), errors="coerce").values,
        "MP": pd.to_numeric(t.get("MP"), errors="coerce").values,
        "WS": pd.to_numeric(t.get("WS"), errors="coerce").values,
        "BPM": pd.to_numeric(t.get("BPM"), errors="coerce").values,
        "VORP": pd.to_numeric(t.get("VORP"), errors="coerce").values,
    })
    out["ROUND"] = (out["PICK"] > 30).astype(int) + 1 if year >= 1989 else 1
    return out.reset_index(drop=True)


def fetch_draft(year: int, force: bool = False) -> pd.DataFrame:
    p = DATA / f"draft__{year}.parquet"
    if p.exists() and not force:
        return pd.read_parquet(p)
    import requests
    url = f"https://www.basketball-reference.com/draft/NBA_{year}.html"
    print(f"  [draft {year}] {url}")
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    df = parse_draft_html(r.text, year)
    df.to_parquet(p)
    time.sleep(SLEEP)
    return df


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="y0", type=int, default=2010)
    ap.add_argument("--to", dest="y1", type=int, default=2021)
    a = ap.parse_args(argv)
    for y in range(a.y0, a.y1 + 1):
        d = fetch_draft(y)
        print(f"  {y}: {len(d)} seçim, {int((d['COLLEGE'] != '').sum())} üniversiteli")


if __name__ == "__main__":
    main()
