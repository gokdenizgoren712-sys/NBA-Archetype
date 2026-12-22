# -*- coding: utf-8 -*-
"""RAPM kontrol noktası + zaman bütçesi + hız eşdeğerliği: yarıda kesilip sürdürülen koşu = kesintisiz koşu."""
import numpy as np
import pandas as pd
import pytest

from src.pbp import derive, derived, rapm
from tests.test_pbp_rapm import sim_obs

SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25"]


def _setup(tmp_path):
    raw = tmp_path / "pbp"
    out = derived.derived_dir(raw)
    out.mkdir(parents=True)
    raw.mkdir(exist_ok=True)
    for i, s in enumerate(SEASONS):
        pd.DataFrame(columns=["GAME_ID", "TEAM_ID", "PERSON_ID", "IN_TIME_REAL", "OUT_TIME_REAL"]).to_parquet(raw / f"{s}__rotation.parquet")   # boş: yalnız sezon listesi için
        obs, _, _ = sim_obs(T=6, per=9, games=120, segs=20, seed=10 + i)
        derived._write(obs, out / f"{s}__rapm_obs.parquet")
    return raw, out


def _frames(out):
    return pd.read_parquet(out / "_all__rapm.parquet")


def test_kesilip_surdurulen_kesintisiz_kosuyla_ayni(tmp_path):
    a_raw, a_out = _setup(tmp_path / "a")
    b_raw, b_out = _setup(tmp_path / "b")
    full = derived.build_rapm(a_raw)
    assert full["complete"] and full["done"] == full["total"] == 4
    # bütçe 0: her çağrıda tam BİR sezon biter (ilk sezon bütçeyi aşmadan başlar), sonra temiz çıkar
    steps = []
    for _ in range(6):
        r = derived.build_rapm(b_raw, budget_s=0)
        steps.append(r)
        if r["complete"]:
            break
    assert [x["seasons"] for x in steps] == [1, 1, 1, 1] and steps[-1]["complete"] and steps[0]["stopped_by_budget"]
    assert steps[0]["done"] == 1 and steps[1]["done"] == 2
    pd.testing.assert_frame_equal(_frames(a_out), _frames(b_out))        # prior zinciri korunur → birebir aynı sonuç
    # biten sezonlar yeniden hesaplanmaz: tekrar çağrı iş yapmaz
    again = derived.build_rapm(b_raw)
    assert again["seasons"] == 0 and again["complete"]


def test_surum_degisince_bastan_ve_needs_rebuild_incomplete(tmp_path, monkeypatch):
    raw, out = _setup(tmp_path)
    derived.build_rapm(raw, budget_s=0)
    prog = derived.rapm_progress(raw)
    assert (prog["done"], prog["total"]) == (1, 4) and prog["pending"][0] == "2022-23"
    # needs_rebuild: F1/F2/F3 olmadığı için başka nedenle döner; RAPM kısmı için doğrudan ilerleme kullanılır
    monkeypatch.setattr(derived, "RAPM_VERSION", "999")
    assert derived.rapm_progress(raw)["done"] == 0                        # eski sürüm sayılmaz
    r = derived.build_rapm(raw)
    assert r["full"] and r["complete"]


def test_istenen_sezon_her_seferinde_yenilenir_ve_eksikler_tamamlanir(tmp_path):
    raw, out = _setup(tmp_path)
    derived.build_rapm(raw, budget_s=0)                                    # 1/4
    r = derived.build_rapm(raw, seasons=[SEASONS[-1]])                     # api'nin çağrı biçimi (son sezon) → eksikleri de tamamlar
    assert r["complete"] and r["done"] == 4 and r["seasons"] == 3
    assert derived.rapm_progress(raw)["pending"] == []


def test_kullanilamayan_sezon_atlanir_ve_tekrar_denenmez(tmp_path):
    raw, out = _setup(tmp_path)
    (out / f"{SEASONS[1]}__rapm_obs.parquet").unlink()                     # gözlem yok, ham pbp de yok → kullanılamaz
    r = derived.build_rapm(raw)
    assert r["complete"] and r["done"] == 4
    meta = derived._read_json(out / "_rapm_meta.json")
    assert SEASONS[1] in meta["seasons_skipped"] and SEASONS[1] not in meta["seasons_built"]


# ── hız: vektörel yollar eskisiyle aynı sonucu verir ─────────────────────────

def _design_loop(obs, players):
    from scipy import sparse
    idx = {int(p): i for i, p in enumerate(players)}
    n, N = len(obs), len(players)
    r, c = [], []
    for k, (off, dfn) in enumerate(zip(obs["off_players"], obs["def_players"])):
        for p in off:
            r.append(k); c.append(1 + idx[int(p)])
        for p in dfn:
            r.append(k); c.append(1 + N + idx[int(p)])
    r.extend(range(n)); c.extend([0] * n)
    return sparse.csr_matrix((np.ones(len(r)), (r, c)), shape=(n, 1 + 2 * N))


def test_design_vektorel_donguyle_ayni():
    obs, _, _ = sim_obs(T=5, per=9, games=30, segs=10, seed=3)
    pl = sorted({int(p) for t in obs["off_players"] for p in t} | {int(p) for t in obs["def_players"] for p in t})
    assert (rapm.design(obs, pl) != _design_loop(obs, pl)).nnz == 0
    shuffled = pl[::-1]                                                    # sıralı olmayan oyuncu listesi de aynı
    assert (rapm.design(obs, shuffled) != _design_loop(obs, shuffled)).nnz == 0


def _rot(overlap):
    rng = np.random.default_rng(0)
    rows = []
    for g in ("0022400001", "0022400002"):
        for tm in (1, 2):
            for p in range(tm * 10, tm * 10 + 8):
                t = 0.0
                while t < 28000:
                    d = float(rng.integers(300, 4000))
                    rows.append(dict(GAME_ID=g, TEAM_ID=tm, PERSON_ID=p, PLAYER_NAME=f"P{p}", IN_TIME_REAL=t, OUT_TIME_REAL=t + d))
                    t += d + float(rng.integers(50, 2000))                 # boşluk bırak → çakışma yok
    df = pd.DataFrame(rows)
    if overlap:
        extra = df.sample(10, random_state=1).copy()
        extra["IN_TIME_REAL"] += 10.0                                      # örtüşen kopya
        df = pd.concat([df, extra], ignore_index=True)
    df.loc[3, "OUT_TIME_REAL"] = np.nan                                    # eksik zaman satırı atılır
    return df.sample(frac=1, random_state=2).reset_index(drop=True)


@pytest.mark.parametrize("overlap", [False, True])
def test_merge_overlaps_hizli_yol_eskisiyle_ayni(overlap, monkeypatch):
    rot = _rot(overlap)
    got = derive.merge_overlaps(rot)
    fast_fn = derive._merge_overlaps_fast
    monkeypatch.setattr(derive, "_merge_overlaps_fast", lambda *a, **k: None)   # yavaş yol
    exp = derive.merge_overlaps(rot)
    pd.testing.assert_frame_equal(got.reset_index(drop=True), exp.reset_index(drop=True), check_dtype=False)
    if not overlap:
        assert fast_fn(rot.dropna(subset=["IN_TIME_REAL", "OUT_TIME_REAL"]), rot,
                                           [c for c in rot.columns if c not in ("IN_TIME_REAL", "OUT_TIME_REAL")]) is not None


def test_butceyle_kesilen_kosu_bir_sonraki_turda_beklemeden_surer(tmp_path, monkeypatch):
    from api import main  # noqa: F401  (DB şemasını kurar)
    from api import pbp_derive
    raw, out = _setup(tmp_path)
    from api.db import get_conn
    monkeypatch.setattr(pbp_derive, "_PROC_START", "2000-01-01 00:00:00")
    with get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO rankit_sync_state(job_name,last_attempt,last_error) VALUES(?,datetime('now','-10 minutes'),'')",
                     (pbp_derive.JOB_NAME,))
    assert pbp_derive.claim(missing=True) is False                         # RETRY penceresi içinde
    pbp_derive._allow_continue()
    assert pbp_derive.claim(missing=True) is True                          # kesilen koşu hemen sürebilir
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_rapm(raw, budget_s=0)
    h = pbp_derive.health()
    assert h["rapm_progress"] == {"done": 1, "total": 4, "next": SEASONS[1:4]}
