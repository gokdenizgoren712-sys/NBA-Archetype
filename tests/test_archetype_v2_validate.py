# -*- coding: utf-8 -*-
"""Arketip v2 eski sezon doğrulama adımı: sahte ham tablolarla (2025-26 tablosu 2024-25 gibi), sync-health okuması ve sessiz yutulan yolların gerçek çağrısı."""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from api import raw_history_sync as rhs
from src import archetype_v2_validate as v2v
from src import raw_history as rh

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def fake_out(tmp_path):
    d = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet")
    folder = tmp_path / rh.FOLDER / "2024-25"
    folder.mkdir(parents=True)
    d.to_parquet(folder / "Base.parquet")                       # tek tablo tüm sütunları taşır (merge_player_tables yalnız Base ile de çalışır)
    man = {"season": "2024-25", "tables": {t: {"status": "ok", "rows": 1} for t in rh.TABLE_NAMES}}
    (folder / rh.MANIFEST).write_text(json.dumps(man), encoding="utf-8")
    shutil.copy(ROOT / "data" / "2025-26__player_scores.parquet", tmp_path / "2024-25__player_scores.parquet")
    return tmp_path


def test_validate_rapor_ve_hata_yok(fake_out):
    res = v2v.validate(fake_out, seasons=["2024-25"])
    s = res["seasons"]["2024-25"]
    assert s["status"] == "ok" and "labels_error" not in s
    assert s["features_available"] == 42 and s["group_share_ok"] is True
    assert res["consecutive"] and res["consecutive"][0]["pair"] == "2024-25→2025-26"
    assert res["consecutive"][0]["v2_same_dominant"] > 0.9            # aynı tablo → aynı grup
    assert res["players"], "tanınan oyuncu tablosu boş (etiket yolu sessizce çalışmadı)"
    one = next(iter(res["players"].values()))
    assert "2024-25" in one and "2025-26" in one
    assert res["summary"]["seasons_validated"] == 1
    assert "bootstrap baskın-grup tutarlılığı" in res["not_measured"]


def test_eksik_ozellik_maskelenir(fake_out):
    f = fake_out / rh.FOLDER / "2024-25" / "Base.parquet"
    d = pd.read_parquet(f)
    for c in ("DEFLECTIONS", "CONTESTED_SHOTS", "BOX_OUTS", "SCREEN_ASSISTS", "CHARGES_DRAWN"):
        if c in d.columns:
            d[c] = None
    d.to_parquet(f)
    s = v2v.validate(fake_out, seasons=["2024-25"])["seasons"]["2024-25"]
    assert s["status"] == "ok" and s["features_available"] < 42 and s["features_missing"]


def test_base_yoksa_sezon_atlanir(tmp_path):
    folder = tmp_path / rh.FOLDER / "2024-25"
    folder.mkdir(parents=True)
    (folder / rh.MANIFEST).write_text(json.dumps({"tables": {t: {"status": "ok"} for t in rh.TABLE_NAMES}}), encoding="utf-8")
    res = v2v.validate(tmp_path, seasons=["2024-25"])
    assert res["seasons"]["2024-25"]["status"] == "no_base_table"


def test_saklama_ve_health(fake_out, monkeypatch):
    summ = v2v.run_and_store(fake_out, seasons=["2024-25"])
    assert summ["players_found"] > 0
    assert v2v.read_stored(fake_out)["seasons_complete"] == ["2024-25"]
    h = rhs._validation_health(fake_out)
    assert h and h["summary"]["seasons_validated"] == 1 and h["players"] and h["consecutive"]
    rhs._validation_status(fake_out, False, "x")
    assert rhs._validation_health(fake_out)["status"]["ok"] is False


def test_validation_yok_iken_health_none(tmp_path):
    assert rhs._validation_health(tmp_path) is None


def test_refresh_icinde_dogrulama_calisir_ve_tekrar_etmez(fake_out, tmp_path, monkeypatch):
    from api import db, season_data as sd
    monkeypatch.setenv("RAW_HISTORY_BACKFILL", "1")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", fake_out)
    calls = []
    real = v2v.run_and_store
    monkeypatch.setattr(v2v, "run_and_store", lambda out, **kw: calls.append(1) or real(out, seasons=["2024-25"]))
    boom = lambda s, t: (_ for _ in ()).throw(ValueError("yanıt tablo değil"))      # noqa: E731
    rhs.refresh(fetch=boom, sleep=0, max_requests=3)
    assert calls == [1]
    h = rhs._validation_health(fake_out)
    assert h and h["status"]["ok"] is True and h["summary"]["players_found"] > 0
    rhs.refresh(force=True, fetch=boom, sleep=0, max_requests=3)                   # bekleme: istek yok → doğrulama da tekrarlanmaz
    assert calls == [1]
