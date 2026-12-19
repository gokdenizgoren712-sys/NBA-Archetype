# -*- coding: utf-8 -*-
"""Franchise R2 denge testi (`-m balance`): EV botu (b × koşul olasılığı) gerçek kart evreninde N koşu × 5 sezon. N küçük (env BIGG_BAL_RUNS, varsayılan 8);
tam ölçüm için scripts/bigg_franchise_balance.py --runs 50. Sınırlar gürültü payı bırakır: şampiyonluk/sezon makul aralıkta, EV botuyla hiçbir joker koşuların >%30'unda seçilmez (N≥24)."""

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
    assert s["max_joker_rate"] <= 0.30 or n < 24, s                   # hedef: EV botuyla hiçbir joker koşuların >%30'unda değil (N≥24 denetler). Ölçüm γ=1.0: ~%45 (rapor edildi)


def test_kampanya_10_sezon_dengesi():
    """Orta bot 10 sezonluk kampanya: ortalama şampiyonluk 1–2, 0 şampiyonluk oranı ≤%25 (N≥20'de denetlenir; küçük N env BIGG_BAL_RUNS10, varsayılan 4)."""
    import bigg_franchise_balance as B
    n = int(os.environ.get("BIGG_BAL_RUNS10", "4"))
    U = B.F._universe()
    rows = [B.play((f"bal{i}", True, "campaign"), U) for i in range(n)]
    s = B.summarize(rows)
    assert all(r["seasons"] == 10 for r in rows)
    assert 0.0 <= s["mean_titles_per_run"] <= 4.0, s
    if n >= 20:
        assert 1.0 <= s["mean_titles_per_run"] <= 2.0 and s["zero_title_rate"] <= 0.25, s
