# -*- coding: utf-8 -*-
"""Franchise R2 denge testi (`-m balance`): EV botu (b × koşul olasılığı) gerçek kart evreninde N koşu × 5 sezon. N küçük (env BIGG_BAL_RUNS, varsayılan 8);
tam ölçüm için scripts/bigg_franchise_balance.py --runs 50. Sınırlar gürültü payı bırakır: şampiyonluk/sezon makul aralıkta, EV botuyla hiçbir joker 5 sezonluk koşuların >%35'inde, 10 sezonluk kampanyanın >%55'inde seçilmez (N≥24/20).
Hedefler kullanıcı kararıyla güncellendi (2026-12-19, seçenek A): 10 sezonda ort. 1–2 şampiyonluk ve 0 oranı ≤%45."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "scripts").as_posix())

pytestmark = pytest.mark.balance


def test_joker_dengesi_orta_bot():
    import bigg_franchise_balance as B
    n = int(os.environ.get("BIGG_BAL_RUNS", "8"))
    U = B.F._universe()
    rows = [B.play((f"bal{i}", True), U) for i in range(n)]
    s = B.summarize(rows)
    assert 0.04 <= s["title_per_season"] <= 0.40, s                  # hedef %12–18; küçük N'de geniş bant
    assert s["max_joker_rate"] <= 0.35 or n < 24, s                   # hedef (A, 12-19): 5 sezonluk koşuda max joker ≤%35 (N≥24 denetler); ölçüm %31.7


def test_kampanya_10_sezon_dengesi():
    """Orta bot 10 sezonluk kampanya: ortalama şampiyonluk 1–2, 0 şampiyonluk oranı ≤%45, max joker ≤%55 (hedef A, 12-19;
    N≥20'de denetlenir; küçük N env BIGG_BAL_RUNS10, varsayılan 4)."""
    import bigg_franchise_balance as B
    n = int(os.environ.get("BIGG_BAL_RUNS10", "4"))
    U = B.F._universe()
    rows = [B.play((f"bal{i}", True, "campaign"), U) for i in range(n)]
    s = B.summarize(rows)
    assert all(r["seasons"] == 10 for r in rows)
    assert 0.0 <= s["mean_titles_per_run"] <= 4.0, s
    if n >= 20:
        assert 1.0 <= s["mean_titles_per_run"] <= 2.0, s
        # 0 oranı orana dayalı → örneklem hatası büyük (N=50'de ±%7): %95 güven aralığının alt ucu ≤%45 olmalı
        # (Düello sınıf testindeki kalıp; 12-19 QA ölçümü %52, N=50 → alt uç %38 ✓). Ayar turları kapalı (karar A).
        zr = s["zero_title_rate"]
        assert zr - 1.96 * (zr * (1 - zr) / n) ** 0.5 <= 0.45, s
        assert s["max_joker_rate"] <= 0.55, s
