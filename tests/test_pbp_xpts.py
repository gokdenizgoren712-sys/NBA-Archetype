# -*- coding: utf-8 -*-
"""B1: xPts / PoE — grup eşlemesi, leave-player-out, gerçek etkiyi yakalama, toplam tutarlılığı (sentetik)."""
import numpy as np
import pandas as pd
import pytest

from src.pbp import xpts


def make_shots(n_players=40, per=300, seed=2, star_boost=0.15, star=0, lone_cell_player=None):
    rng = np.random.default_rng(seed)
    rows = []
    for pid in range(1, n_players + 1):
        for _ in range(per):
            three = rng.random() < 0.4
            if three:
                ang = rng.uniform(0.3, np.pi - 0.3)
                x, y = 235 * np.cos(ang), 235 * np.sin(ang)
                base = 0.36
            else:
                x, y = rng.normal(0, 40), rng.uniform(0, 60)
                base = 0.58
            p = base + (star_boost if pid == star + 1 else 0.0)
            made = int(rng.random() < p)
            sub = rng.choice(["Jump Shot", "Pullup Jump Shot", "Layup", "Driving Layup"] if not three else ["Jump Shot", "Step Back Jump Shot"])
            rows.append(dict(person_id=pid, subtype=sub, made=made, pts=made * (3 if three else 2), value3=three, x=float(x), y=float(y)))
    return pd.DataFrame(rows)


def test_shot_group():
    assert xpts.shot_group("Driving Layup") == "rim" and xpts.shot_group("Alley Oop Dunk Shot") == "rim"
    assert xpts.shot_group("Step Back Jump Shot") == "pullup" and xpts.shot_group("Pullup Jump Shot") == "pullup"
    assert xpts.shot_group("Fadeaway Jumper") == "pullup" and xpts.shot_group("Jump Shot") == "jump"
    assert xpts.shot_group("Hook Shot") == "other" and xpts.shot_group(None) == "other" and xpts.shot_group("") == "other"


@pytest.fixture(scope="module")
def table():
    sh = make_shots()
    cells = xpts.expected(xpts.prepare(sh))
    groups = xpts.by_group(cells)
    return sh, cells, groups, xpts.summarize(groups)


def test_gercek_etkiyi_yakalar_ve_lig_sifira_yakin(table):
    _, _, _, s = table
    star = s[s["person_id"] == 1].iloc[0]
    rest = s[s["person_id"] != 1]
    assert star["poe_per100"] > 25 and star["poe"] > 0           # +15pp isabet ≈ +40/100 şut
    assert abs(rest["poe_per100"].mean()) < 3.0                   # diğerleri lig beklentisinde
    assert (s["poe_se_per100"] > 0).all()


def test_toplam_tutarlilik(table):
    _, cells, groups, s = table
    assert cells["fga"].sum() == groups["fga"].sum() == s["fga"].sum()
    assert abs(s["pts"].sum() - s["xpts"].sum()) / s["pts"].sum() < 0.04


def test_leave_player_out_kendi_atisi_beklentiyi_sisirmez():
    """Tek başına bir hücrede 60 atış atıp %90 isabet eden oyuncunun beklentisi kendi %60'ına çekilmez."""
    sh = make_shots(n_players=30, per=200, star_boost=0.0)
    rng = np.random.default_rng(9)
    lone = pd.DataFrame(dict(person_id=999, subtype="Jump Shot", made=(rng.random(60) < 0.90).astype(int), value3=False,
                             x=rng.normal(150, 1, 60), y=rng.normal(250, 1, 60)))          # kimsenin atmadığı uzak orta mesafe
    lone["pts"] = lone["made"] * 2
    cells = xpts.expected(xpts.prepare(pd.concat([sh, lone], ignore_index=True)))
    mine = cells[cells["person_id"] == 999]
    assert mine["fga"].sum() == 60
    # bu hücrede başka atış yok → p ebeveyne (lig 'jump' 2'lik ortalaması) düşer, kendi ~0.90'a değil (lig 2'lik ≈0.58'e düşer)
    assert (mine["p"] < 0.7).all()
    assert float(mine["xpts"].sum()) < float(mine["pts"].sum())


def test_bos_ve_koordinatsiz():
    assert xpts.expected(xpts.prepare(pd.DataFrame(columns=["person_id", "subtype", "made", "pts", "value3", "x", "y"]))).empty
    sh = make_shots(n_players=3, per=10)
    sh.loc[:, "x"] = np.nan
    assert xpts.prepare(sh).empty
    assert xpts.summarize(xpts.by_group(xpts.expected(xpts.prepare(sh)))).empty


# ── türetme + API (F4 adımı) ────────────────────────────────────────────────

def test_f4_eksik_adim_yalniz_o_adimi_kosturur(tmp_path):
    """Sürüm aynı, yalnız yeni adım eklendi → TÜM sezonlarda yalnız eksik adım; eski adımların dosyası yeniden yazılmaz."""
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
    import test_pbp_f4 as t4
    from src.pbp import derived
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    for season in ("2023-24", "2024-25"):
        Store(raw).write_table(season, "pbp", t4.shot_pbp())
        t4.players().assign(SEASON=season).to_parquet(raw / f"{season}__gamelog_player.parquet", index=False)
    out = derived.derived_dir(raw)
    derived.build_f4(raw, arch_loader=lambda s: {})
    for season in ("2023-24", "2024-25"):                       # 'xpts' öncesi duruma getir: dosyaları sil, meta'dan adımı çıkar
        (out / f"{season}__shot_xpts.parquet").unlink()
        (out / f"{season}__shot_xpts_hex.parquet").unlink()
    meta = derived._read_json(out / "_f4_meta.json")
    meta["steps"] = [x for x in meta["steps"] if x != "xpts"]
    derived._write_json(meta, out / "_f4_meta.json")
    before = {p.name: p.stat().st_mtime_ns for p in out.glob("*__assists.parquet")}
    r = derived.build_f4(raw, seasons=["2024-25"], arch_loader=lambda s: {})
    assert r["ok"] and not r["full"] and r["seasons"] == 2
    for season in ("2023-24", "2024-25"):
        assert (out / f"{season}__shot_xpts.parquet").exists() and (out / f"{season}__shot_xpts_hex.parquet").exists()
    after = {p.name: p.stat().st_mtime_ns for p in out.glob("*__assists.parquet")}
    assert after["2023-24__assists.parquet"] == before["2023-24__assists.parquet"]      # eski sezonun asist ağı DOKUNULMADI
    assert after["2024-25__assists.parquet"] != before["2024-25__assists.parquet"]      # istenen (en yeni) sezonda tüm adımlar yenilenir
    assert derived._read_json(out / "_f4_meta.json")["steps"] == sorted(derived.F4_STEPS)


def test_api_shot_quality(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
    import test_pbp_f4 as t4
    from fastapi.testclient import TestClient

    from api import main, pbp_derive, pbp_history
    from src.pbp import derived
    from src.pbp.store import Store
    raw = tmp_path / "pbp"
    Store(raw).write_table("2024-25", "pbp", t4.shot_pbp())
    t4.players().assign(SEASON="2024-25").to_parquet(raw / "2024-25__gamelog_player.parquet", index=False)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    derived.build_f4(raw, arch_loader=lambda s: {})
    pbp_history.invalidate()
    c = TestClient(main.app)
    q = c.get("/api/history/shot-quality?person_id=11").json()
    assert q["person_id"] == 11 and q["fga"] == 4 and {"xpts", "poe_per100", "groups", "note", "league_xpts_per_shot"} <= set(q)
    assert abs(q["poe"] - (q["pts"] - q["xpts"])) < 0.01 and q["groups"]
    assert c.get("/api/history/shot-quality?player=zzz").json()["code"] == "history.player_not_found"
    assert c.get("/api/history/shot-quality").json()["code"] == "history.player_required"
    ld = c.get("/api/history/shot-quality/leaders?min_fga=1&sort=hardest").json()
    assert ld["players"] and ld["players"][0]["xpts_per_shot"] <= ld["players"][-1]["xpts_per_shot"]
    sm = c.get("/api/history/shot-map?person_id=11").json()
    assert "xpts_diff" in sm["hexes"][0]
