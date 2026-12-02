# -*- coding: utf-8 -*-
"""Yeni NBA sezonu verisi gelince site ona geçmeli, eski sezon arşivde kalmalı.

2026-12: "2025-26" api/main.py'de ~80 yerde sabitti; 2026-27 başladığında
site eski sezonda kaldı. Artık güncel sezon = player_scores dosyası olan en
yeni sezon (api/season_data.py), önce volume'a (SEASON_DATA_DIR) bakılır.
"""
import shutil

import pytest


@pytest.fixture()
def rolled(tmp_path, monkeypatch):
    """Volume'da sahte bir 2026-27: 2025-26 skor dosyasının kopyası."""
    from api import season_data as sd
    import api.main as m

    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path)
    sd.invalidate()
    src = sd.DATA / "2025-26__player_scores.parquet"
    if not src.exists():
        pytest.skip("2025-26 skor dosyası yok")
    shutil.copy(src, tmp_path / "2026-27__player_scores.parquet")
    sd.invalidate()
    yield m
    sd.invalidate()


def test_newest_scores_file_becomes_the_current_season(rolled):
    from api import season_data as sd
    assert sd.current_season() == "2026-27"
    assert sd.season_file("2026-27", "player_scores").parent == sd.SEASON_DIR   # volume önce
    assert sd.scored_seasons()[:2] == ["2026-27", "2025-26"]


def test_site_switches_and_keeps_last_season_in_the_archive(rolled):
    from fastapi.testclient import TestClient
    with TestClient(rolled.app) as c:
        seasons = c.get("/api/seasons").json()
        assert seasons["current"] == "2026-27"
        assert seasons["seasons"][:2] == ["2026-27", "2025-26"]
        assert c.get("/api/meta").json()["season"] == "2026-27"
        name = c.get("/api/players", params={"limit": 1}).json()["players"][0]["PLAYER_NAME"]
        # Önceki sezon zengin skor yolundan açılmaya devam eder (boolean tarihsel değil).
        old = c.get("/api/historical/2025-26", params={"limit": 5}).json()
        assert old["total"] > 0
        teams = c.get("/api/game/teams").json()["teams"]
        assert teams and teams == c.get("/api/game/teams", params={"season": "2026-27"}).json()["teams"]
        rs = c.get("/api/player/career", params={"name": name}).json()["recent_seasons"]
        assert rs[0]["season"] == "2026-27"
        assert "2025-26" in [r["season"] for r in rs]                    # arşiv sezonu kaybolmadı


def test_without_any_scores_file_the_fallback_season_is_used(tmp_path, monkeypatch):
    from api import season_data as sd
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path / "vol")
    monkeypatch.setattr(sd, "DATA", tmp_path / "repo")
    sd.invalidate()
    try:
        assert sd.current_season() == sd.FALLBACK_SEASON
    finally:
        sd.invalidate()
