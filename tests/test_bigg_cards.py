# -*- coding: utf-8 -*-
"""Big Games / kart üretici: statü aralıkları, nadirlik payları, tarihsel tahmin, maaş monotonluğu, determinizm, endpoint."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from api import arcade as AR  # noqa: E402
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


def test_tarihsel_estimated_ve_rozetsiz():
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


def test_scores_ve_player_id():
    m = C.make_cards(synth(), "2020-21", False)[0]
    assert set(m["scores"]) == set(C.NOUNS) | set(C.MODIFIERS) and isinstance(m["player_id"], int)
    assert all(0 <= v <= 1 for v in m["scores"].values())
    h = C.make_cards(synth(historical=True), "1985-86", True)[0]
    assert set(h["scores"]) == set(C.NOUNS)


def test_slug_ve_pozisyon():
    assert C.archetype_slug("Rim Runner") == "rim-runner" and C.archetype_slug("x") is None
    df = synth(100, historical=True); df["POSITION"] = ""
    assert all(c["position"] in C._POSITIONS for c in C.make_cards(df, "1985-86", True))


@pytest.fixture()
def client(monkeypatch, tmp_path):
    cs = C.make_cards(synth(300), "2020-21", False)
    monkeypatch.setattr(C, "build_cards", lambda s: cs if s == "2020-21" else [])
    monkeypatch.setattr(C, "card_by_id", lambda i: next((c for c in cs if c["id"] == i), None))
    app = FastAPI(); app.include_router(AR.router)
    return TestClient(app), cs


def test_endpoint(client):
    tc, cs = client
    r = tc.get("/api/arcade/cards", params={"season": "2020-21", "limit": 5})
    assert r.status_code == 200 and len(r.json()["cards"]) == 5 and r.json()["total"] == len(cs)
    r = tc.get("/api/arcade/cards", params={"season": "2020-21", "rarity": "star", "class_group": "defense"})
    assert r.status_code == 200 and all(c["rarity"] == "star" and c["class_group"] == "defense" for c in r.json()["cards"])
    assert tc.get("/api/arcade/cards", params={"season": "1900-01"}).status_code == 404
    assert tc.get("/api/arcade/cards", params={"season": "2020-21", "rarity": "x"}).status_code == 422
    assert tc.get(f"/api/arcade/cards/{cs[0]['id']}").json()["id"] == cs[0]["id"]
    assert tc.get("/api/arcade/cards/1:2020-21").status_code == 404
