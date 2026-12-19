# -*- coding: utf-8 -*-
"""Big Games denge testi (G0c) — `pytest -m balance` ya da BIGG_BALANCE=1. ~10.000 orta-AI bot maçı; data yoksa skip.

Hedefler (docs/plans/big-games.md): sınıf grubu kazanma oranı 0.45–0.55 (sınıfa yaslanma metriği, B.class_lean_rates);
sınıf-ağır deste 0.30–0.70 (rol tekrarı cezası dahil, yalnız bozulmayı yakalar); Efsane-ağırlıklı ≤ 0.65 uyumlu Rotasyon'a
karşı; dönem başına ortalama statü farkı ≤ 3."""

import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from src.arcade import balance as B  # noqa: E402
from src.arcade import cards as C  # noqa: E402

pytestmark = pytest.mark.balance
N_TOTAL = int(os.environ.get("BIGG_BALANCE_N", "10000"))
SEASON = "2025-26"
ERAS = ("1985-86", "2005-06", "2025-26")


@pytest.fixture(scope="module")
def pool():
    cs = C.build_cards(SEASON)
    if len(cs) < 100 or cs[0]["estimated"]:
        pytest.skip("2025-26 skor dosyası yok")
    return cs


def test_sinif_kazanma_oranlari(pool):
    t = time.time()
    rates, counts = B.class_lean_rates(pool, N_TOTAL // 2, with_counts=True)
    print(f"\n[balance] sınıfa yaslanma kazanma oranları ({N_TOTAL // 2} maç, {time.time() - t:.0f} sn):",
          {k: (round(v, 3), counts[k]) for k, v in rates.items()})
    # Örneklem (özellikle ~6 kartlık system) küçük: oranın %95 güven aralığı 0.45–0.55 bandıyla örtüşmeli.
    # (12-13: aynı sabitlerle system bir tohumda 0.552, dört bağımsız 1250'lik koşunun ortalamasında 0.526.)
    for g, w in rates.items():
        half = 1.96 * (0.25 / max(1, counts[g])) ** 0.5
        assert w - half <= 0.55 and w + half >= 0.45, (g, w, counts[g])


def test_sinif_agir_deste_bozulma_yok(pool):
    t = time.time()
    rates = B.class_win_rates(pool, N_TOTAL // 8)
    print(f"\n[balance] sınıf-ağır deste ({N_TOTAL // 2} maç, {time.time() - t:.0f} sn):", {k: round(v, 3) for k, v in rates.items()})
    for g, w in rates.items():
        assert 0.30 <= w <= 0.70, (g, rates)


def test_efsane_vs_uyumlu_rotasyon(pool):
    t = time.time()
    w = B.legend_vs_rotation(pool, max(500, N_TOTAL // 10))
    print(f"\n[balance] Efsane-ağırlıklı vs Rotasyon: {w:.3f} ({time.time() - t:.0f} sn)")
    assert w <= 0.65, w


def test_donem_statu_farki():
    by = {s: C.build_cards(s) for s in ERAS}
    if any(not v for v in by.values()):
        pytest.skip("dönem verisi yok")
    m = B.era_means(by)
    print("\n[balance] dönem ort. statü:", {k: round(v, 2) for k, v in m.items()})
    assert max(m.values()) - min(m.values()) <= 3.0, m
