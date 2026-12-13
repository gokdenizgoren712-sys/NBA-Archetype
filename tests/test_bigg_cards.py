# -*- coding: utf-8 -*-
"""Big Games / kart üretici: statü aralıkları, nadirlik payları, tarihsel tahmin, maaş monotonluğu, determinizm (endpoint testi: test_bigg_cards_api.py)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from src.arcade import cards as C  # noqa: E402


@pytest.fixture(autouse=True)
def _ref(monkeypatch):
    """Gerçek data/ dosyasına bağımlı olma: maaş referansı sentetik."""
    monkeypatch.setattr(C, "_salary_ref", lambda: np.linspace(0.2, 0.85, 200))


def synth(n=1000, historical=False, seed=3) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        row = {"PLAYER_ID": 1000 + i, "PLAYER_NAME": f"P{i}", "TEAM_ABBREVIATION": "AAA",
               "POSITION": C._POSITIONS[i % 5], "GP": int(r.integers(5, 83)) if i else 82, "AGE": 22 + i % 15,
               "overall_score": float(r.uniform(0.2, 0.85)), "primary_arch": C.NOUNS[i % 12]}
        if i % 9 == 0:
            row["overall_score"] = np.nan   # örneklemi az oyuncu
        for nn in C.NOUNS:
            row[f"score_{nn}"] = float(r.uniform(0, 1))
        if historical:
            row["BPM"] = float(r.normal(0, 3)) if i % 7 else np.nan
            row.pop("AGE")
        else:
            row["OBPM"], row["DBPM"] = float(r.normal(0, 2)), float(r.normal(0, 1.5))
            for m in C.MODIFIERS:
                row[f"score_{m}"] = float(r.uniform(0, 1))
        rows.append(row)
    return pd.DataFrame(rows)


def test_statlar_aralik_ve_tavan():
    cs = C.make_cards(synth(), "2020-21", False)
    cap = {r[0]: r[2] for r in C.RARITIES}
    assert len(cs) > 300
    for c in cs:
        for k in ("off", "dfn", "chem"):
            assert 1 <= c[k] <= 99
            assert c[k] <= cap[c["rarity"]]
        assert c["class_group"] in C.CLASS_GROUPS and c["id"].endswith(":2020-21")


def test_havuz_sezon_goreli():
    df = synth()
    cs = C.make_cards(df, "2020-21", False)
    assert len(cs) == (df.GP >= 0.30 * df.GP.max()).sum()


def test_nadirlik_paylari():
    cs = C.make_cards(synth(3000), "2020-21", False)
    n = len(cs)
    share = {r: sum(c["rarity"] == r for c in cs) / n for r in C.RARITY_NAMES}
    for r, exp in (("legend", .01), ("star", .04), ("starter", .15), ("rotation", .30), ("bench", .50)):
        assert abs(share[r] - exp) < 0.02, (r, share)


def test_overall_olmayan_legend_star_olamaz():
    df = synth(1500)
    cs = {c["name"]: c for c in C.make_cards(df, "2020-21", False)}
    unrated = df[df.overall_score.isna()].PLAYER_NAME
    assert all(cs[n]["rarity"] not in ("legend", "star") for n in unrated if n in cs)


def test_tarihsel_estimated_ve_rozetsiz(monkeypatch):
    monkeypatch.setattr(C, "mod_models", lambda: {})          # model yok (temiz kurulum) → rozet yok
    cs = C.make_cards(synth(historical=True), "1985-86", True)
    assert cs and all(c["estimated"] is True and c["badges"] == [] and c["age"] is None for c in cs)
    assert all(not c["estimated"] for c in C.make_cards(synth(), "2020-21", False))


def test_tarihsel_takas_tekrari_tek_kart():
    df = synth(200, historical=True)
    dup = df.iloc[[1]].copy(); dup["GP"] = 3
    cs = C.make_cards(pd.concat([df, dup]), "1985-86", True)
    assert len({c["id"] for c in cs}) == len(cs)


def test_maas_overall_ile_monoton():
    # G0c: maaş = overall pct ⊕ oyun-içi değer pct harmanı → overall ile güçlü ama tam olmayan sıra ilişkisi
    cs = C.make_cards(synth(), "2020-21", False)
    sal = [c["salary"] for c in cs]
    assert min(sal) >= 4 and max(sal) <= 30
    xs = [i / 100 for i in range(101)]
    ys = [C.salary_for(x) for x in xs]
    assert ys == sorted(ys) and ys[0] == 4 and ys[-1] == 30
    import pandas as pd
    df = pd.DataFrame(cs)
    assert df["salary"].corr(df["overall_pct"], method="spearman") > 0.6


def test_deterministik():
    a = C.make_cards(synth(), "2020-21", False)
    assert a == C.make_cards(synth(), "2020-21", False)


def test_rozet_limiti_ve_guc():
    limit = {r[0]: r[3] for r in C.RARITIES}
    cs = C.make_cards(synth(), "2020-21", False)
    assert any(c["badges"] for c in cs)
    for c in cs:
        assert len(c["badges"]) <= limit[c["rarity"]]
        pw = [b["power"] for b in c["badges"]]
        assert pw == sorted(pw, reverse=True) and all(1 <= x <= 99 for x in pw)


def test_scores_ve_player_id(monkeypatch):
    m = C.make_cards(synth(), "2020-21", False)[0]
    assert set(m["scores"]) == set(C.NOUNS) | set(C.MODIFIERS) and isinstance(m["player_id"], int)
    assert all(0 <= v <= 1 for v in m["scores"].values())
    monkeypatch.setattr(C, "mod_models", lambda: {})
    h = C.make_cards(synth(historical=True), "1985-86", True)[0]
    assert set(h["scores"]) == set(C.NOUNS)


def test_slug_ve_pozisyon():
    assert C.archetype_slug("Rim Runner") == "rim-runner" and C.archetype_slug("x") is None
    df = synth(100, historical=True); df["POSITION"] = ""
    assert all(c["position"] in C._POSITIONS for c in C.make_cards(df, "1985-86", True))


def _fake_models():
    """Sentetik model: Scoring R² kapısını geçer (PTS'ten öğrenmiş), Speed geçmez."""
    n = len(C.NOUNS) + 9
    w = np.zeros(n); w[0] = 1.0
    mk = lambda ok, r2: {"model": {"mu": np.zeros(n), "sd": np.ones(n), "w": w, "b0": 0.0}, "r2": r2, "ok": ok, "n": 999,
                         "quantiles": np.linspace(0.05, 0.95, 200)}
    return {"Scoring": mk(True, 0.9), "Speed": mk(False, 0.2)}


def test_tarihsel_rozet_yalniz_r2_gecen_modifier(monkeypatch):
    monkeypatch.setattr(C, "mod_models", _fake_models)
    df = synth(600, historical=True)
    df["PTS"] = np.random.default_rng(1).uniform(2, 35, len(df)); df["MIN"] = 30.0
    cs = C.make_cards(df, "1995-96", True)
    names = {b["name"] for c in cs for b in c["badges"]}
    assert names == {"Scoring"}                                  # Speed R² altı → yok
    limit = {r[0]: r[3] for r in C.RARITIES}
    assert all(c["estimated"] and len(c["badges"]) <= limit[c["rarity"]] for c in cs)
    assert all("Scoring" in c["scores"] and "Speed" not in c["scores"] for c in cs)
    assert all(1 <= b["power"] <= 99 for c in cs for b in c["badges"])
    assert cs == C.make_cards(df, "1995-96", True)                # deterministik
    # en yüksek PTS'li oyuncu Scoring rozetini taşır, en düşüğü taşımaz
    top = max(cs, key=lambda c: c["scores"]["Scoring"]); low = min(cs, key=lambda c: c["scores"]["Scoring"])
    assert any(b["name"] == "Scoring" for b in top["badges"]) or top["rarity"] == "bench"
    assert not any(b["name"] == "Scoring" for b in low["badges"])


def test_mod_modelleri_gercek_veride_r2_kapisi():
    C.mod_models.cache_clear()
    m = C.mod_models()
    if not m:
        pytest.skip("modern + tarihsel veri yok")
    assert all(v["ok"] == (v["r2"] >= C.HIST_BADGE_MIN_R2) for v in m.values())
    assert sum(v["ok"] for v in m.values()) >= 5 and any(not v["ok"] for v in m.values())
    cs = C.build_cards("2005-06")
    if cs and cs[0]["estimated"]:
        ok = {k for k, v in m.items() if v["ok"]}
        seen = {b["name"] for c in cs for b in c["badges"]}
        assert seen and seen <= ok
        share = sum(1 for c in cs if c["badges"]) / len(cs)
        assert 0.2 < share < 0.8, share
