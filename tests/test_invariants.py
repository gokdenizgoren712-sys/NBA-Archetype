# -*- coding: utf-8 -*-
"""A1 — Değişmezlik (invariant) testleri (docs/plans/istatistik-guclendirme.md).

Skor motorunun "ne olursa olsun doğru olmalı" özellikleri: monotonluk, ölçek değişmezliği, lig taşınabilirliği,
pozisyon maskesi, kart/maaş monotonluğu. SENTETİK veriyle çalışır (ağ/ham veri yok).

Bu dosya canlı formülü DEĞİŞTİRMEZ; kırılan bir değişmezlik "bulgu"dur: `xfail(strict=True)` + gerekçe olarak burada
belgelenir (düzeltme/öneri ayrı iş, onaylı tasarım kararıysa Gökdeniz'e). strict=True: bulgu kapanırsa test XPASS ile
kırılır ve işaret kaldırılır.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "config", ROOT / "src", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import signatures as sg                      # noqa: E402
from src import engine, score_compat         # noqa: E402

N = 240
SIGSETS = {"modern": sg.COMPONENT_SIGNATURES, "fallback": sg.FALLBACK_SIGNATURES}
POS5 = ["PG", "SG", "SF", "PF", "C"]


def _all_metrics() -> list[str]:
    ms = set()
    for s in SIGSETS.values():
        for c in s.values():
            ms |= set(c["metrics"])
    return sorted(ms)


def synth(n: int = N, seed: int = 7) -> pd.DataFrame:
    """Tüm imza metriklerini taşıyan sentetik lig (hepsi pozitif; persantil motoru için yeterli)."""
    rng = np.random.default_rng(seed)
    d = {m: rng.lognormal(0.0, 0.6, n) for m in _all_metrics()}
    df = pd.DataFrame(d)
    df["PLAYER_ID"] = np.arange(1, n + 1)
    df["PLAYER_NAME"] = [f"P{i}" for i in range(1, n + 1)]
    df["TEAM_ABBREVIATION"] = [f"T{i % 30}" for i in range(n)]
    df["POSITION"] = [POS5[i % 5] for i in range(n)]
    df["GP"] = 70
    df["MIN"] = rng.uniform(20, 36, n)
    df["BPM"] = rng.normal(0, 2.5, n)
    return df


# ── 1) Bileşen monotonluğu ──────────────────────────────────────────────────────

def _cases():
    for set_name, s in SIGSETS.items():
        for comp, spec in s.items():
            for m, ms in spec["metrics"].items():
                yield pytest.param(set_name, comp, m, ms["higher"], id=f"{set_name}-{comp}-{m}")


@pytest.mark.parametrize("set_name,comp,metric,higher", list(_cases()))
def test_bilesen_monotonluk(set_name, comp, metric, higher):
    """Bir imza metriği 'iyi' yönde artınca o bileşenin skoru DÜŞMEZ; 'kötü' yönde artınca YÜKSELMEZ."""
    sigset = SIGSETS[set_name]
    df = synth()
    base_val = df.loc[0, metric]
    cols = sorted({m for c in sigset.values() for m in c["metrics"]})

    def score_of(val):
        d = df.copy()
        d.loc[0, metric] = val
        pct = engine.compute_percentiles(d, cols)
        return float(engine.score_component(pct, comp, sigset).iloc[0])

    lo, hi = score_of(base_val * 0.05), score_of(base_val * 20.0)    # aynı metrik, küçük → büyük ham değer
    if higher:
        assert hi >= lo - 1e-12, f"{comp}.{metric} higher=True ama değer artınca skor düştü ({lo:.4f}→{hi:.4f})"
    else:
        assert hi <= lo + 1e-12, f"{comp}.{metric} higher=False ama değer artınca skor yükseldi ({lo:.4f}→{hi:.4f})"


@pytest.mark.parametrize("set_name", list(SIGSETS))
def test_imza_agirliklari_gecerli(set_name):
    """Ağırlıklar pozitif, 'min' olmayan imzalarda toplam 1; threshold (0,1) aralığında."""
    for comp, spec in SIGSETS[set_name].items():
        assert 0.0 < spec["percentile_threshold"] < 1.0, comp
        if spec.get("mode") == "min":                      # AND-kapısı: w kullanılmaz
            continue
        ws = [m["w"] for m in spec["metrics"].values()]
        assert all(w > 0 for w in ws), comp
        if True:
            assert sum(ws) == pytest.approx(1.0, abs=1e-6), f"{comp} ağırlık toplamı {sum(ws)}"


# ── 2) Ölçek değişmezliği ───────────────────────────────────────────────────────

@pytest.mark.parametrize("set_name", list(SIGSETS))
def test_olcek_degismezligi(set_name):
    """Her ham metriği (kendi) pozitif sabitle çarpmak persantilleri ve bileşen skorlarını DEĞİŞTİRMEZ."""
    sigset = SIGSETS[set_name]
    df = synth()
    rng = np.random.default_rng(3)
    scaled = df.copy()
    for m in _all_metrics():
        scaled[m] = df[m] * float(rng.uniform(0.01, 500))
    a, _ = engine.predict_components(df, sigset=sigset)
    b, _ = engine.predict_components(scaled, sigset=sigset)
    pd.testing.assert_frame_equal(a, b, check_exact=False, atol=1e-12)


# ── 3) Uçtan uca (build_score_table) ────────────────────────────────────────────

@pytest.fixture
def season_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(score_compat, "SEASON_INPUT_DIR", tmp_path)
    return tmp_path


def _write(season_dir, df, league="nba", season="2025-26"):
    prefix = "" if league == "nba" else f"{league}__"
    df.to_parquet(season_dir / f"{prefix}{season}__merged.parquet", index=False)


def _table(season_dir, df, league="nba"):
    _write(season_dir, df, league)
    return score_compat.build_score_table("2025-26", league=league)


def test_lig_tasinabilirligi(season_dir):
    """Aynı ham profil NBA/NCAA/G-League/EuroLeague'de AYNI noun skorunu verir (lige-özel dallanma yok).
    İstisna yalnız LEAGUE_EXCLUDED_NOUNS (sütun hiç üretilmez); primary_arch ligde z-skorla yeniden atandığından
    bilinçli olarak karşılaştırılmaz."""
    df = synth()
    ref = _table(season_dir, df, "nba")
    for league in ("gleague", "ncaa", "euroleague"):
        out = _table(season_dir, df, league)
        excluded = score_compat.LEAGUE_EXCLUDED_NOUNS.get(league, set())
        for noun in sg.CORE_NOUNS + sg.MODIFIER_TAGS:
            col = f"score_{noun}"
            if noun in excluded:
                assert col not in out.columns, f"{league}: {noun} hariç tutulmalıydı"
                continue
            assert col in out.columns, f"{league}: {col} yok"
            np.testing.assert_allclose(out[col].to_numpy(float), ref[col].to_numpy(float), atol=1e-9,
                                       err_msg=f"{league} {col} NBA'den farklı")


def test_pozisyon_kisa_kod(season_dir):
    """Uzun-form / bozuk POSITION girdisi çıktıda PG/SG/SF/PF/C'ye normalize edilir (NOUN_POSITION_MASK kısa kod bekler)."""
    df = synth()
    long_forms = ["Guard", "Forward", "Center", "Guard-Forward", "Forward-Center", "Point Guard", "G", "F", "C"]
    df["POSITION"] = [long_forms[i % len(long_forms)] for i in range(len(df))]
    out = _table(season_dir, df)
    bad = sorted(set(out["POSITION"].astype(str)) - set(score_compat.POS5_CODES))
    assert not bad, f"kısa kod olmayan POSITION: {bad}"


def test_pozisyon_maskesi_primary(season_dir):
    """NOUN_POSITION_MASK dışındaki pozisyonun primary_arch'ı o noun OLAMAZ (NBA yolu)."""
    out = _table(season_dir, synth())
    viol = []
    for _, r in out.iterrows():
        allowed = sg.NOUN_POSITION_MASK.get(r["primary_arch"])
        if allowed is not None and str(r["POSITION"]).upper() not in allowed:
            viol.append((r["PLAYER_NAME"], r["POSITION"], r["primary_arch"]))
    assert not viol, f"{len(viol)} ihlal, örnek: {viol[:5]}"


def test_primary_arch_ve_overall_aralik(season_dir):
    out = _table(season_dir, synth())
    assert set(out["primary_arch"]) <= set(sg.CORE_NOUNS)
    ov = out["overall_score"].dropna()
    assert len(ov) and ov.between(0, 1).all()
    for noun in sg.CORE_NOUNS:
        assert out[f"score_{noun}"].between(0, 1).all(), noun


def test_overall_bpm_monotonluk(season_dir):
    """Başka hiçbir şey değişmeden BPM artarsa overall_score DÜŞMEZ."""
    df = synth()
    lo = _table(season_dir, df)
    d2 = df.copy()
    d2["BPM"] = d2["BPM"] + 3.0
    hi = _table(season_dir, d2)
    a, b = lo["overall_score"].to_numpy(float), hi["overall_score"].to_numpy(float)
    assert (b >= a - 1e-9).all()


def test_overall_noun_monotonluk(season_dir):
    """Bir oyuncunun TÜM imza metrikleri 'iyi' yönde artınca (başkaları sabit) overall_score DÜŞMEZ."""
    df = synth()
    base = _table(season_dir, df)["overall_score"].to_numpy(float)
    bad = []
    rng = np.random.default_rng(11)
    for i in rng.choice(len(df), 25, replace=False):
        d = df.copy()
        for comp, spec in sg.COMPONENT_SIGNATURES.items():
            for m, ms in spec["metrics"].items():
                d.loc[i, m] = df.loc[i, m] * (1.5 if ms["higher"] else 0.6)
        up = _table(season_dir, d)["overall_score"].to_numpy(float)[i]
        if up < base[i] - 1e-9:
            bad.append((int(i), round(float(base[i]), 4), round(float(up), 4)))
    assert not bad, f"{len(bad)}/25 oyuncuda tüm metrikler iyileşince overall düştü: {bad[:5]}"


# ── 4) Kart / maaş ──────────────────────────────────────────────────────────────

def test_salary_for_monoton():
    from src.arcade import cards
    xs = np.linspace(0.0, 1.0, 2001)
    ys = [cards.salary_for(x) for x in xs]
    assert all(b >= a for a, b in zip(ys, ys[1:])), "salary_for persantilde azalan bölge var"
    assert ys[0] == 4 and ys[-1] == 30


def test_stat_of_monoton():
    from src.arcade import cards
    xs = np.linspace(0.0, 1.0, 1001)
    for cap in (60, 79, 99):
        ys = [cards.stat_of(x, cap) for x in xs]
        assert all(b >= a for a, b in zip(ys, ys[1:])) and 1 <= min(ys) and max(ys) <= cap


# ── 5) Gerçek (repoya girmiş) çıktılarda POSITION biçimi ────────────────────────

def _real_files():
    return sorted((ROOT / "data").glob("*player_scores.parquet"))


# BULGU A1-1 (2026-12-22): repoya girmiş 11 NBA sezon çıktısında (2013-14…2021-22, 2023-24, 2024-25) toplam 27 oyuncunun
# POSITION'ı uzun-form ("Forward", "Guard-Forward"…). Bu dosyalar assign_pos5 düzeltmesinden ÖNCE üretilmiş artıklar:
# o oyuncuların maskeli noun skorları ~0.3× cezalı (uzun-form hiçbir maskede yok). Güncel build_score_table yolu bunu
# üretmiyor (test_pozisyon_kisa_kod geçiyor). Çözüm veri yeniden üretimi (formül değil) — onaylı kararlara dokunmaz.
# strict=False: sezon dosyası yeniden üretilince test kendiliğinden geçer.
@pytest.mark.xfail(reason="A1-1: eski sezon çıktılarında uzun-form POSITION artığı (yeniden üretilmeli)", strict=False)
@pytest.mark.parametrize("path", _real_files(), ids=lambda p: p.name)
def test_gercek_player_scores_pozisyon_kisa_kod(path):
    d = pd.read_parquet(path, columns=["POSITION"])
    bad = sorted(set(d["POSITION"].dropna().astype(str)) - set(score_compat.POS5_CODES))
    assert not bad, f"{path.name}: kısa kod olmayan POSITION {bad}"


def test_evidence_rozeti(season_dir):
    """A3: evidence = dakikaya göre low/med/high; 'low' ⇔ overall_score hesaplanmadı; dakika arttıkça düşmez."""
    df = synth()
    df["GP"] = np.where(np.arange(len(df)) % 3 == 0, 82, 40)
    df["MIN"] = np.tile([8.0, 18.0, 30.0], len(df))[:len(df)]
    out = _table(season_dir, df)
    assert set(out["evidence"]) <= {"low", "med", "high"}
    assert ((out["evidence"] == "low") == out["overall_score"].isna()).all()
    rank = {"low": 0, "med": 1, "high": 2}
    o = out.sort_values("eff_games")
    r = o["evidence"].map(rank).to_numpy()
    assert (np.diff(r) >= 0).all()
