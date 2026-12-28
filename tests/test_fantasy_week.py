# -*- coding: utf-8 -*-
"""Fantasy "geçen hafta" tablosu (src/fantasy/week_table.py + api/fantasy_week.py): sahte maç logu, ağ yok."""

import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from api.main import app  # noqa: E402
import api.db as DB  # noqa: E402
from api import fantasy_week as fw  # noqa: E402
from api.auth import get_current_user  # noqa: E402
from src.fantasy import week_table as wt  # noqa: E402

# Geçmişte bir takvim (testler her tarihte "tamamlanmış hafta" görsün): 2020-10-19 (Pzt) …
W = [(1, "2020-10-20", "2020-10-25"), (2, "2020-10-26", "2020-11-01"), (3, "2020-11-02", "2020-11-08"), (4, "2020-11-09", "2020-11-15")]
TEAMS = [f"T{i:02d}" for i in range(10)]
STAR, RISER, SLUMP = 1, 125, 2


def weeks_df():
    return pd.DataFrame([{"WEEK": n, "START": s, "END": e, "DAYS": 7, "ALL_STAR_MERGED": False, "IS_PLAYOFF": False} for n, s, e in W])


def team_weeks_df():
    rows = []
    for n, _, _ in W:
        for i, t in enumerate(TEAMS):
            rows.append({"TEAM": t, "WEEK": n, "GAMES": 3 + (i % 2), "B2B": i % 3, "GAMES_EXPECTED": float(3 + (i % 2)), "IS_PLAYOFF": False})
    return pd.DataFrame(rows)


def gamelogs(boost=True):
    """130 oyuncu; hafta 1-2: 3 maç (6 maçlık geçmiş), hafta 3: 2 maç. Oyuncu i: baz ~ (131-i). Hafta 3'te STAR iyi, SLUMP kötü, RISER (düşük sıra) patlama."""
    rows = []
    dates = {1: ["2020-10-21", "2020-10-23", "2020-10-24"], 2: ["2020-10-27", "2020-10-29", "2020-10-31"], 3: ["2020-11-03", "2020-11-07"]}
    for pid in range(1, 131):
        team = TEAMS[pid % 10]
        for wk, ds in dates.items():
            for k, d in enumerate(ds):
                f = (131 - pid) / 130.0
                pts, reb, ast, stl, blk, tov = 6 + 24 * f, 2 + 8 * f, 1 + 6 * f, 0.5 + 1.2 * f, 0.3 + 1.0 * f, 1 + 2 * f
                mn = 12 + 22 * f
                if boost and wk == 3:
                    if pid == STAR:
                        pts, reb, ast = pts * 1.6, reb * 1.5, ast * 1.5
                    if pid == SLUMP:
                        pts, reb, ast = pts * 0.4, reb * 0.4, ast * 0.4
                    if pid == RISER:
                        pts, reb, ast, stl, mn = 28.0, 9.0, 6.0, 2.0, 30.0
                rows.append({"PLAYER_ID": pid, "PLAYER_NAME": f"Player {pid}", "TEAM_ABBREVIATION": team, "GAME_ID": f"{team}-{d}", "GAME_DATE": d,
                             "MIN": mn, "FGM": round(pts / 2.4), "FGA": round(pts / 1.1), "FG3M": round(pts / 12), "FTM": round(pts / 6), "FTA": round(pts / 5),
                             "REB": round(reb), "AST": round(ast), "STL": round(stl), "BLK": round(blk), "TOV": round(tov), "PTS": round(pts)})
    return pd.DataFrame(rows)


def proj_df():
    return pd.DataFrame({"PLAYER_ID": range(1, 131), "PTS": 12.0, "REB": 4.0, "AST": 3.0, "STL": 1.0, "BLK": 0.5, "TOV": 1.5})


TODAY = dt.date(2020, 11, 16)          # hafta 4 bitti (11-15) → son tamamlanmış hafta = 4; testlerde etiketle hafta 3'ü seçeriz
LABEL3 = wt.iso_label(dt.date(2020, 11, 2))


def table(label=LABEL3, **kw):
    return wt.build_week_table(gamelogs(**kw), proj_df(), weeks_df(), team_weeks_df(), label, TODAY)


def sec(t, sid):
    return next(s for s in t["sections"] if s["id"] == sid)


def test_week_resolution_labels_default_and_errors():
    assert wt.iso_label(dt.date(2020, 11, 2)) == "2020-W45"
    d = wt.resolve_week(weeks_df(), None, dt.date(2020, 11, 10))          # hafta 3 bitti, 4 sürüyor
    assert d["week_no"] == 3 and d["completed"]
    d = wt.resolve_week(weeks_df(), "2020-W45", dt.date(2020, 11, 4))
    assert d["week_no"] == 3 and not d["completed"] and d["started"]
    with pytest.raises(LookupError):
        wt.resolve_week(weeks_df(), "2021-W20")
    with pytest.raises(LookupError):
        wt.resolve_week(weeks_df(), None, dt.date(2020, 10, 22))            # hiçbir hafta bitmedi
    for bad in ("2020-45", "abc", "2020-W99"):
        with pytest.raises(ValueError):
            wt.parse_week_label(bad)
    m = pd.DataFrame([{"WEEK": 1, "START": "2021-02-15", "END": "2021-02-28", "ALL_STAR_MERGED": True, "IS_PLAYOFF": False}])
    assert wt.resolve_week(m, "2021-W08", dt.date(2021, 3, 5))["week_no"] == 1      # birleşik hafta iki ISO haftasını da kapsar


def test_contract_shape_and_sections():
    t = table()
    assert {"title", "week", "range", "generated_at", "sections"} <= t.keys() and t["week"] == LABEL3 and t["completed"]
    assert [s["id"] for s in t["sections"]] == ["fp_leaders", "cat_leaders", "over", "under", "risers", "schedule"]
    for s in t["sections"]:
        keys = {c["key"] for c in s["columns"]}
        assert s["rows"] and all(set(r) >= keys for r in s["rows"]), s["id"]
        assert all(c["type"] in {"rank", "text", "int", "num", "pct"} for c in s["columns"])


def test_fp_leaders_scoring_and_order():
    t = table()
    rows = sec(t, "fp_leaders")["rows"]
    assert rows[0]["player"] == "Player 1" and len(rows) == wt.TOP_N
    assert [r["fp"] for r in rows] == sorted((r["fp"] for r in rows), reverse=True)
    gl = gamelogs()
    p1 = gl[(gl.PLAYER_ID == 1) & (gl.GAME_DATE >= "2020-11-02")]
    exp = (p1.PTS + 1.2 * p1.REB + 1.5 * p1.AST + 3 * p1.STL + 3 * p1.BLK - p1.TOV).sum()
    assert rows[0]["fp"] == pytest.approx(exp, abs=0.06) and rows[0]["games"] == 2


def test_cat_leaders_value_sorted_and_strengths():
    rows = sec(table(), "cat_leaders")["rows"]
    vals = [r["value"] for r in rows]
    assert vals == sorted(vals, reverse=True) and rows[0]["player"] in {"Player 1", "Player 2", "Player 3"}
    assert rows[0]["strengths"]


def test_over_under_and_risers_find_the_planted_players():
    t = table()
    over, under, ris = sec(t, "over")["rows"], sec(t, "under")["rows"], sec(t, "risers")["rows"]
    assert over[0]["player"] == "Player 1" and over[0]["diff"] > 0
    assert under[0]["player"] == "Player 2" and under[0]["diff"] < 0 and [r["diff"] for r in under] == sorted(r["diff"] for r in under)
    assert [r["diff"] for r in over] == sorted((r["diff"] for r in over), reverse=True)
    assert all(r["source"] == "season avg before week" for r in over)          # hafta öncesi ≥6 maç var → proje değil
    assert ris and ris[0]["player"] == f"Player {RISER}" and ris[0]["delta"] > 10 and ris[0]["season_mpg"] < ris[0]["mpg"]
    assert all(r["player"] != "Player 1" for r in ris)                          # yıldızlar "yükselen" sayılmaz


def test_projection_used_when_no_history():
    gl = gamelogs()
    gl = gl[gl.GAME_DATE >= "2020-11-02"]                                        # hafta öncesi log yok
    t = wt.build_week_table(gl, proj_df(), weeks_df(), team_weeks_df(), LABEL3, TODAY)
    srcs = {r["source"] for r in sec(t, "over")["rows"] + sec(t, "under")["rows"]}
    assert srcs <= {"projection"}
    assert sec(t, "risers")["rows"] == []


def test_schedule_counts_and_edge():
    t = table()
    rows = sec(t, "schedule")["rows"]
    assert len(rows) == 10 and all(r["games_this_week"] == 2 for r in rows)
    nxt = [r["games_next_week"] for r in rows]
    assert nxt == sorted(nxt, reverse=True) and set(nxt) == {3, 4}
    assert sum(r["edge"] for r in rows) == pytest.approx(0, abs=0.05)
    assert max(r["edge"] for r in rows) == pytest.approx(0.5)


def test_no_games_in_week_raises_lookup():
    with pytest.raises(LookupError):
        wt.build_week_table(gamelogs().query("GAME_DATE < '2020-11-02'"), proj_df(), weeks_df(), team_weeks_df(), LABEL3, TODAY)


# ── API ─────────────────────────────────────────────────────────────────────

@pytest.fixture
def api(tmp_path, monkeypatch):
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("DELETE FROM fantasy_week_snapshots")
        c.commit()
    gamelogs().to_parquet(tmp_path / f"{fw.SEASON}__player_gamelogs.parquet")
    proj_df().to_parquet(tmp_path / f"{fw.SEASON}__fantasy_projections.parquet")
    weeks_df().to_parquet(tmp_path / f"{fw.SEASON}__fantasy_weeks.parquet")
    team_weeks_df().to_parquet(tmp_path / f"{fw.SEASON}__fantasy_team_weeks.parquet")
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    who = {"role": "admin"}
    app.dependency_overrides[get_current_user] = lambda: {"sub": "1", "role": who["role"]}
    yield TestClient(app), who, tmp_path
    app.dependency_overrides.pop(get_current_user, None)


def test_endpoint_admin_only_and_contract(api):
    c, who, _ = api
    r = c.get("/api/admin/content/fantasy-week", params={"week": LABEL3})
    assert r.status_code == 200
    j = r.json()
    assert j["week"] == LABEL3 and j["snapshot"] is False and len(j["sections"]) == 6
    who["role"] = "user"
    assert c.get("/api/admin/content/fantasy-week").status_code == 403
    assert c.get("/api/admin/content/fantasy-week/weeks").status_code == 403


def test_endpoint_default_week_is_last_completed(api):
    c, _, _ = api
    # takvim 2020'de: son tamamlanmış hafta = 4, loglar yalnız 1-3'ü kapsıyor → açık 404 (boş tablo değil)
    r = c.get("/api/admin/content/fantasy-week")
    assert r.status_code == 404 and "No games" in r.json()["detail"]


def test_endpoint_errors(api):
    c, _, _ = api
    assert c.get("/api/admin/content/fantasy-week", params={"week": "nope"}).status_code == 422
    assert c.get("/api/admin/content/fantasy-week", params={"week": "2031-W10"}).status_code == 404
    assert c.get("/api/admin/content/fantasy-week", params={"week": wt.iso_label(dt.date(2020, 11, 9))}).status_code == 404   # logsuz hafta


def test_snapshot_stored_reused_and_refresh(api):
    c, _, tmp = api
    a = c.get("/api/admin/content/fantasy-week", params={"week": LABEL3}).json()
    b = c.get("/api/admin/content/fantasy-week", params={"week": LABEL3}).json()
    assert a["snapshot"] is False and b["snapshot"] is True and b["generated_at"] == a["generated_at"]
    gamelogs(boost=False).to_parquet(tmp / f"{fw.SEASON}__player_gamelogs.parquet")      # veri değişti
    assert c.get("/api/admin/content/fantasy-week", params={"week": LABEL3}).json()["sections"][0]["rows"][0]["fp"] == a["sections"][0]["rows"][0]["fp"]
    n = c.get("/api/admin/content/fantasy-week", params={"week": LABEL3, "refresh": "1"}).json()
    assert n["sections"][0]["rows"][0]["fp"] != a["sections"][0]["rows"][0]["fp"]
    ws = c.get("/api/admin/content/fantasy-week/weeks").json()["weeks"]
    assert ws[0]["week"] >= ws[-1]["week"] and next(w for w in ws if w["week"] == LABEL3)["snapshot"] and all(w["completed"] for w in ws)


def test_monday_snapshot_tick(api, monkeypatch):
    c, _, tmp = api
    ET = wt.ET
    fw_weeks = pd.DataFrame([{"WEEK": 1, "START": "2020-11-02", "END": "2020-11-08", "DAYS": 7, "ALL_STAR_MERGED": False, "IS_PLAYOFF": False}])
    fw_weeks.to_parquet(tmp / f"{fw.SEASON}__fantasy_weeks.parquet")
    sunday = dt.datetime(2020, 11, 8, 23, 0, tzinfo=ET)
    monday_early = dt.datetime(2020, 11, 9, 7, 0, tzinfo=ET)
    monday = dt.datetime(2020, 11, 9, 9, 0, tzinfo=ET)
    assert fw.snapshot_tick(sunday) is None and fw.snapshot_tick(monday_early) is None             # henüz zamanı değil
    assert fw.snapshot_tick(monday) == "2020-W45"
    assert fw.snapshot_tick(monday) is None                                                       # ikinci kez üretmez
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM fantasy_week_snapshots").fetchone()[0] == 1
    # loglar haftanın sonuna ulaşmadıysa bekler
    with DB.get_conn() as conn:
        conn.execute("DELETE FROM fantasy_week_snapshots"); conn.commit()
    gamelogs().query("GAME_DATE < '2020-11-05'").to_parquet(tmp / f"{fw.SEASON}__player_gamelogs.parquet")
    assert fw.snapshot_tick(monday) is None


def test_risers_use_real_yahoo_ownership_when_available():
    own = {RISER: 12.5, 50: 3.0, 60: -4.0}                                      # 60: düşen → listede olmaz
    t = wt.build_week_table(gamelogs(), proj_df(), weeks_df(), team_weeks_df(), LABEL3, TODAY, owned_change=own)
    ris = sec(t, "risers")
    assert ris["title"].endswith("(Yahoo ownership)") and [r["player"] for r in ris["rows"]] == [f"Player {RISER}", "Player 50"]
    assert ris["rows"][0]["owned_change"] == 12.5
    none = wt.build_week_table(gamelogs(), proj_df(), weeks_df(), team_weeks_df(), LABEL3, TODAY, owned_change={999: 5.0})   # eşleşen yok → proxy
    assert sec(none, "risers")["title"] == "Waiver risers (production jump)"
