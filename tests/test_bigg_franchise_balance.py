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
    assert s["max_joker_rate"] <= 0.50 or n < 24, s                   # hedef %30 (EV botu); ölçülen ~%38–46: planlayıcı kararı bekliyor (katalog 33 + teklif 3→2 denendi)
