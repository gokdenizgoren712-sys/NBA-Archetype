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
    assert h and h["summary"]["seasons_validated"] == 1 and h["players_found"] > 0 and h["consecutive"] and "players" not in h
    rhs._validation_status(fake_out, False, "x")
    assert rhs._validation_health(fake_out)["status"]["ok"] is False


def test_validation_yok_iken_health_none(tmp_path):
    assert rhs._validation_health(tmp_path) is None


@pytest.fixture()
def srv(fake_out, tmp_path, monkeypatch):
    """Doğrulama AYRI süreçte koşar; testte süreç yerine süreç-içi sahte çalıştırıcı (çocuk kodunun kendisi gerçek: v2v.run_and_store)."""
    import types
    from api import db, season_data as sd
    monkeypatch.setenv("RAW_HISTORY_BACKFILL", "1")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", fake_out)
    calls = []
    real = v2v.run_and_store

    def runner(cmd, **kw):
        calls.append(kw)
        out = Path(cmd[cmd.index("--out") + 1])
        summ = real(out)
        return types.SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"ok": True, "summary": summ, "seconds": 1.5, "peak_mb": 200.0}))
    monkeypatch.setattr(rhs, "VALIDATION_RUNNER", runner)
    return fake_out, calls


def test_refresh_icinde_dogrulama_calisir_ve_tekrar_etmez(srv):
    out, calls = srv
    boom = lambda s, t: (_ for _ in ()).throw(ValueError("yanıt tablo değil"))      # noqa: E731
    rhs.refresh(fetch=boom, sleep=0, max_requests=3)
    assert len(calls) == 1
    h = rhs._validation_health(out)
    assert h and h["status"]["ok"] is True and h["summary"]["players_found"] > 0 and h["players_found"] > 0 and "players" not in h
    rhs.refresh(force=True, fetch=boom, sleep=0, max_requests=3)                   # bekleme: istek yok, sonuç güncel → tekrar yok
    assert len(calls) == 1


def _complete_all(out):
    for s in rh.seasons():
        f = out / rh.FOLDER / s
        f.mkdir(parents=True, exist_ok=True)
        (f / rh.MANIFEST).write_text(json.dumps({"tables": {t: {"status": "ok"} for t in rh.TABLE_NAMES}}), encoding="utf-8")


def test_cekim_bitmisken_sonuc_yoksa_bir_kez_calisir(srv):
    out, calls = srv
    (out / "x").mkdir(exist_ok=True)
    only = [s for s in rh.seasons() if s != "2024-25"]
    for s in only:                                                   # diğer sezonlar manifestli ama Base yok → atlanır
        f = out / rh.FOLDER / s; f.mkdir(parents=True, exist_ok=True)
        (f / rh.MANIFEST).write_text(json.dumps({"tables": {t: {"status": "ok"} for t in rh.TABLE_NAMES}}), encoding="utf-8")
    for s in rh.old_seasons():                                       # eski sezonlar (1996-2012) de bitmiş: çekim yok
        f = out / rh.FOLDER / s; f.mkdir(parents=True, exist_ok=True)
        (f / rh.MANIFEST).write_text(json.dumps({"tables": {t: {"status": "ok"} for t in rh.OLD_TABLE_NAMES}}), encoding="utf-8")
    assert rhs.refresh(fetch=lambda s, t: 1 / 0, sleep=0) is None    # pending yok → refresh doğrulamaya düşer
    assert len(calls) == 1
    rhs.refresh(force=True, fetch=lambda s, t: 1 / 0, sleep=0)
    assert len(calls) == 1


def test_bekleme_sirasinda_calisir(srv):
    out, calls = srv
    st = out / rh.FOLDER; st.mkdir(exist_ok=True)
    man = rh.read_manifest(out, "2023-24") or {"season": "2023-24", "tables": {}}
    man["tables"]["Base"] = {"status": "error", "kind": "blocked", "error": "403", "at": rh._now()}
    (st / "2023-24").mkdir(exist_ok=True)
    (st / "2023-24" / rh.MANIFEST).write_text(json.dumps(man), encoding="utf-8")
    (st / rh.STATE).write_text(json.dumps({"halted": {"season": "2023-24", "table": "Base", "kind": "blocked", "wait_hours": 48},
                                           "next_try_not_before": "2999-01-01T00:00:00Z"}), encoding="utf-8")
    if not rh.waiting_until(out):
        pytest.skip("bekleme biçimi bu sürümde farklı")
    assert rhs.refresh(fetch=lambda s, t: 1 / 0, sleep=0) is None
    assert len(calls) == 1


def test_surum_degisince_yeniden_hesaplanir(srv, monkeypatch):
    out, calls = srv
    assert rhs.validate_if_needed() is True and len(calls) == 1
    assert rhs.validate_if_needed() is False and len(calls) == 1
    monkeypatch.setattr(v2v, "VALIDATION_VERSION", v2v.VALIDATION_VERSION + 1)
    assert rhs.validate_if_needed() is True and len(calls) == 2


def test_hata_sonrasi_6_saat_bekler(srv, monkeypatch):
    out, calls = srv
    import types
    good = rhs.VALIDATION_RUNNER
    assert rhs.validate_if_needed() is True and len(calls) == 1
    prev = (out / "archetype_v2" / "_era_validation.json").read_bytes()
    monkeypatch.setattr(v2v, "VALIDATION_VERSION", v2v.VALIDATION_VERSION + 1)            # yeniden hesap gerekir
    bad = lambda cmd, **kw: (calls.append(kw), types.SimpleNamespace(returncode=1, stderr="Traceback boom", stdout=""))[1]      # noqa: E731
    monkeypatch.setattr(rhs, "VALIDATION_RUNNER", bad)
    assert rhs.validate_if_needed() is False and len(calls) == 2
    st = rhs._validation_health(out)["status"]
    assert st["ok"] is False and "boom" in st["error"]
    assert (out / "archetype_v2" / "_era_validation.json").read_bytes() == prev            # önceki sağlam sonuç silinmedi
    assert rhs.validate_if_needed() is False and len(calls) == 2                           # 6 saat dolmadı
    sf = out / "archetype_v2" / "_era_validation_status.json"
    d = json.loads(sf.read_text()); d["at"] = "2020-01-01T00:00:00Z"; sf.write_text(json.dumps(d))
    monkeypatch.setattr(rhs, "VALIDATION_RUNNER", good)
    assert rhs.validate_if_needed() is True and len(calls) == 3                             # 6 saat geçti → yeniden denendi


def test_zaman_asimi_ve_env(srv, monkeypatch):
    import subprocess
    out, calls = srv
    seen = {}

    def slow(cmd, **kw):
        seen.update(kw); seen["cmd"] = cmd
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    monkeypatch.setattr(rhs, "VALIDATION_RUNNER", slow)
    assert rhs.validate_if_needed() is False
    assert seen["timeout"] == rhs.VALIDATION_TIMEOUT_SECONDS == 1800
    assert seen["env"]["OMP_NUM_THREADS"] == "1" and seen["env"]["OPENBLAS_NUM_THREADS"] == "1" and seen["cmd"][1:3] == ["-m", "src.archetype_v2_validate"]
    assert "timed out" in rhs._validation_health(out)["status"]["error"]
    assert v2v.read_stored(out) is None                                                     # sonuç yok, yarım dosya da yok
    assert not list((out / "archetype_v2").glob("*.tmp"))


def test_gercek_alt_surec_status_seconds_peak(fake_out, tmp_path, monkeypatch):
    """Çalıştırıcı enjekte edilmeden GERÇEK subprocess: sonuç atomik yazılır, status'ta seconds/peak_mb, çocuk nice=10."""
    from api import db, season_data as sd
    monkeypatch.setenv("RAW_HISTORY_BACKFILL", "1")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", fake_out)
    monkeypatch.setattr(rhs, "VALIDATION_RUNNER", None)
    assert rhs.validate_if_needed() is True
    assert v2v.read_stored(fake_out)["version"] == v2v.VALIDATION_VERSION
    assert not list((fake_out / "archetype_v2").glob("*.tmp"))
    st = json.loads((fake_out / "archetype_v2" / "_era_validation_status.json").read_text())
    assert st["ok"] is True and st["seconds"] > 0 and st["peak_mb"] > 50


def test_run_and_store_hata_onceki_sonucu_korur(fake_out, monkeypatch):
    v2v.run_and_store(fake_out, seasons=["2024-25"])
    f = fake_out / "archetype_v2" / "_era_validation.json"
    prev = f.read_bytes()
    monkeypatch.setattr(v2v, "validate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("hesap patladı")))
    with pytest.raises(RuntimeError):
        v2v.run_and_store(fake_out)
    assert f.read_bytes() == prev and not list(f.parent.glob("*.tmp"))


def test_health_boyutu_kucuk(srv):
    out, calls = srv
    rhs.validate_if_needed()
    import json as _j
    fat = v2v.read_stored(out)
    base = fat["seasons"]["2024-25"]
    for y in range(2013, 2024):                                      # 12 sezonluk gerçek boyutu simüle et
        fat["seasons"][f"{y}-{(y+1)%100:02d}"] = base
    fat["players"] = {f"Oyuncu {i}": {f"{y}-{(y+1)%100:02d}": {"label": "Scoring Three-Level Ecosystem/Engine", "share": 0.62} for y in range(2013, 2025)} for i in range(60)}
    (out / "archetype_v2" / "_era_validation.json").write_text(_j.dumps(fat), encoding="utf-8")
    h = _j.dumps(rhs._validation_health(out), default=str)
    assert len(h.encode()) < 60_000, len(h)


def test_admin_ucu_tam_cikti_verir_ve_admin_ister(srv):
    from fastapi.testclient import TestClient
    from api.main import app
    from api.auth import require_admin
    out, calls = srv
    rhs.validate_if_needed()
    c = TestClient(app)
    assert c.get("/api/admin/raw-history/validation").status_code in (401, 403)
    app.dependency_overrides[require_admin] = lambda: {"sub": "t", "role": "admin"}
    try:
        r = c.get("/api/admin/raw-history/validation")
    finally:
        app.dependency_overrides.pop(require_admin, None)
    assert r.status_code == 200 and r.json()["players"] and r.json()["version"] == v2v.VALIDATION_VERSION


def test_sync_health_detail_era_players(srv):
    from fastapi.testclient import TestClient
    from api.main import app
    out, calls = srv
    rhs.validate_if_needed()
    c = TestClient(app)
    base = c.get("/api/rankit/sync-health").json()
    assert "era_players" not in base
    assert c.get("/api/rankit/sync-health?detail=bilinmeyen").json().keys() == base.keys()
    r = c.get("/api/rankit/sync-health?detail=era_players").json()
    rows = r["era_players"]
    assert rows and set(rows[0]) == {"player", "season", "label", "share", "label_now", "hybrid"}
    assert {x["season"] for x in rows} >= {"2024-25", "2025-26"} and all(x["label"] for x in rows)
    r.pop("era_players")
    assert r.keys() == base.keys()


def test_analiz_health_kucuk_ve_detail_era_analysis(srv):
    from fastapi.testclient import TestClient
    from api.main import app
    out, calls = srv
    rhs.validate_if_needed()
    st = v2v.read_stored(out)
    a = st["analysis"]
    assert st["version"] == v2v.VALIDATION_VERSION and set(a) >= {"adjectives", "kappa", "bootstrap_dominant", "margin_curve_1996_17_features", "defense", "era_pbp"}
    assert not any(isinstance(v, dict) and v.get("error") for v in a.values()), {k: v.get("error") for k, v in a.items() if isinstance(v, dict)}
    h = rhs._validation_health(out)
    assert h["analysis"]["adjectives"]["rules"]["z"]["pairs"] > 0 and h["analysis"]["defense"]["shai_rank_by_season"]
    assert len(json.dumps(h, default=str).encode()) < 60_000
    c = TestClient(app)
    base = c.get("/api/rankit/sync-health").json()
    assert "era_analysis" not in base and len(json.dumps(base["raw_history"], default=str).encode()) < 60_000
    r = c.get("/api/rankit/sync-health?detail=era_analysis").json()
    assert r["era_analysis"]["kappa"]["pairs"] and "players" in r["era_analysis"]["defense"]
    r.pop("era_analysis")
    assert r.keys() == base.keys()


def test_era_pbp_runs_after_the_main_result_and_never_loses_it(tmp_path, monkeypatch):
    from src import archetype_v2_validate as v2v
    v2v._store(tmp_path, {"version": 3, "analysis": {"kappa": 1}})
    monkeypatch.setattr(v2v.era, "server_pbp_report", lambda out: {"skipped": "depo yok"})
    v2v.add_era_pbp(tmp_path)
    assert v2v.read_stored(tmp_path)["analysis"] == {"kappa": 1, "era_pbp": {"present": False, "skipped": "depo yok"}}

    def boom(out):
        raise MemoryError("x")
    monkeypatch.setattr(v2v.era, "server_pbp_report", boom)
    v2v.add_era_pbp(tmp_path)
    assert v2v.read_stored(tmp_path)["analysis"]["era_pbp"]["error"] == "MemoryError"

    calls = []

    def good(out):
        calls.append(1)
        rep = {"n": 200, "1996+": {"gain_same_dominant": 0.02}}
        (out / "archetype_v2" / "_era_pbp.json").write_text(json.dumps(rep), encoding="utf-8")
        return rep
    monkeypatch.setattr(v2v.era, "server_pbp_report", good)
    v2v.add_era_pbp(tmp_path); v2v.add_era_pbp(tmp_path)                    # ikinci çağrı yeniden hesaplamaz
    got = v2v.read_stored(tmp_path)["analysis"]
    assert calls == [1] and got["kappa"] == 1 and got["era_pbp"]["1996+"]["gain_same_dominant"] == 0.02


def test_era_pbp_reads_the_store_next_to_the_season_files(tmp_path, monkeypatch):
    from src import archetype_v2_era as era
    seen = []
    monkeypatch.setattr(era, "load_pbp_shots", lambda season, root=None: seen.append(root))
    era.server_pbp_report(tmp_path)
    (tmp_path / "pbp").mkdir()
    era.server_pbp_report(tmp_path)
    assert seen == [None, tmp_path / "pbp"]


def test_ortak_uzay_entegrasyon(tmp_path, monkeypatch):
    """4 tam sezon (2025-26 + 3 gürültülü kopya): pooled_stage çalışır, hata yutulmaz; era_players yeni alanlarla; health <60 KB."""
    import numpy as np
    from api import db, season_data as sd
    from src import archetype_v2_pooled as pl
    monkeypatch.setenv("RAW_HISTORY_BACKFILL", "1")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(sd, "SEASON_DIR", tmp_path)
    d = pd.read_parquet(ROOT / "data" / "2025-26__merged_bref.parquet")
    rng = np.random.default_rng(5)
    num = [c for c in ("PTS", "AST", "REB", "STL", "BLK", "FGA", "USG_PCT") if c in d.columns]
    for s in ("2022-23", "2023-24", "2024-25"):
        f = tmp_path / rh.FOLDER / s; f.mkdir(parents=True)
        x = d.copy()
        for c in num:
            x[c] = pd.to_numeric(x[c], errors="coerce") * rng.normal(1, 0.03, len(x))
        x.to_parquet(f / "Base.parquet")
        (f / rh.MANIFEST).write_text(json.dumps({"tables": {t: {"status": "ok"} for t in rh.TABLE_NAMES}}), encoding="utf-8")
        shutil.copy(ROOT / "data" / "2025-26__player_scores.parquet", tmp_path / f"{s}__player_scores.parquet")
    real = pl.k_table
    monkeypatch.setattr(pl, "k_table", lambda pool, **kw: real(pool, ks=(5,), n_boot=2, folds=3, budget=kw.get("budget", 60)))
    res = v2v.validate(tmp_path, seasons=["2022-23", "2023-24", "2024-25"])
    ps = res["analysis"]["pooled_space"]
    assert "error" not in ps and ps["chosen_K"] == 5 and set(ps["k_table"]["by_K"]) == {"5"}
    assert ps["alignment"]["mean_profile_cosine_to_current"] > 0.7 and ps["changes_2025_26"]["players"] > 100
    assert ps["era_agreement"]["1996+"]["seasons"] == 3 and ps["ambiguity_pg_05"]["1996+"]["ambiguous_share"] > 0
    assert ps["kappa"]["pooled_space"]["v2_5"]["kappa"] > 0 and res["analysis"]["adjectives_pooled"]["rules"]["combo"]["pairs"] > 0
    pv = res["players_v2"]
    assert pv and all(set(c) >= {"label", "share", "hybrid", "label_now"} for by in pv.values() for c in by.values())
    v2v._store(tmp_path, res)
    h = rhs._validation_health(tmp_path)
    assert h["analysis"]["pooled_space"]["k_table"]["by_K"]["5"]["bootstrap_dominant"]["n"] == 2
    assert len(json.dumps(h, default=str).encode()) < 60_000
    from fastapi.testclient import TestClient
    from api.main import app
    rows = TestClient(app).get("/api/rankit/sync-health?detail=era_players").json()["era_players"]
    assert rows and set(rows[0]) == {"player", "season", "label", "share", "label_now", "hybrid"}
