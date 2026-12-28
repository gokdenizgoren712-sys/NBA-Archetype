# -*- coding: utf-8 -*-
"""Dakika uyuşmazlığı kabul kuralı: her koşul için ayrı ret, başka uyuşmazlık türü, F3/RAPM/kapsam bağlantısı (gerçek boru hattıyla)."""
import json

import pandas as pd
import pytest

from src.pbp import coverage, derived, minutes_rule as mr, rotation_audit as ra
from src.pbp.derive import player_minutes
from src.pbp.store import Store
from test_pbp_f3 import GID, pbp, rotation

SEASON = "2024-25"


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    import api.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    return tmp_path


def base_m(**kw):
    m = {"devs": [1.5], "teams_dev": [1], "ratio": {"1": 1.0, "2": 1.0}, "not5_share": 0.0, "events": 10, "off_court": 0, "not_in_rot": 0}
    m.update(kw)
    return m


def test_accept_and_each_rejection_separately():
    assert mr.accept_game(base_m()) == (True, [])
    assert mr.accept_game(base_m(devs=[2.5]))[0] is True                                  # sınır dahil
    assert mr.accept_game(base_m(devs=[2.6])) == (False, ["max_diff"])
    assert mr.accept_game(base_m(devs=[-3.0])) == (False, ["max_diff"])                   # yön fark etmez
    assert mr.accept_game(base_m(not5_share=0.02)) == (False, ["not5"])
    assert mr.accept_game(base_m(ratio={"1": 1.0, "2": 1.02})) == (False, ["team_ratio"])
    assert mr.accept_game(base_m(ratio={"1": 0.98, "2": 1.0})) == (False, ["team_ratio"])
    assert mr.accept_game(base_m(ratio={})) == (False, ["team_ratio"])                    # kutu yoksa kabul yok
    assert mr.accept_game(base_m(off_court=1)) == (False, ["off_court"])
    assert mr.accept_game(base_m(events=0)) == (False, ["no_events"])                     # doğrulanamayan maç kabul edilmez


def _store(tmp_path, note="min:1", pbp_status="done", box_shift=0.0, pbp_df=None):
    raw = tmp_path / "pbp"
    s = Store(raw)
    rot = rotation()
    pm = player_minutes(rot).set_index("PERSON_ID")["MIN"]
    team = rot.drop_duplicates("PERSON_ID").set_index("PERSON_ID")["TEAM_ID"]
    box = pd.DataFrame([{"GAME_ID": GID, "TEAM_ID": int(team[p]), "PLAYER_ID": int(p), "PLAYER_NAME": f"P{int(p)}", "TEAM_ABBREVIATION": "T", "MIN": float(m) + (box_shift if p == 11 else 0.0)} for p, m in pm.items()])
    s.write_table(SEASON, "rotation", rot); s.write_table(SEASON, "pbp", pbp() if pbp_df is None else pbp_df); s.write_table(SEASON, "gamelog_player", box)
    s.mark_many(SEASON, "rotation", [{"game_id": GID, "status": "mismatch", "note": note}])
    s.mark_many(SEASON, "pbp", [{"game_id": GID, "status": pbp_status}])
    return raw, s


def test_min_only_games_requires_only_minutes_and_done_pbp(tmp_path):
    _, s = _store(tmp_path)
    assert mr.min_only_games(s, SEASON) == ([GID], 1)
    s.mark_many(SEASON, "rotation", [{"game_id": GID, "status": "mismatch", "note": "min:1; not5:2"}])
    assert mr.min_only_games(s, SEASON) == ([], 1)                                        # başka uyuşmazlık türü: kabul adayı değil
    s.mark_many(SEASON, "rotation", [{"game_id": GID, "status": "mismatch", "note": "min:1"}])
    s.mark_many(SEASON, "pbp", [{"game_id": GID, "status": "mismatch", "note": "PTS:1"}])
    assert mr.min_only_games(s, SEASON) == ([], 1)                                        # pbp done değil


def test_accepted_ids_rejections_and_cache(tmp_path):
    raw, s = _store(tmp_path)
    out = derived.derived_dir(raw)
    assert mr.accepted_ids(s, SEASON, out) == {GID}
    c = mr.read_cache(out, SEASON)
    assert c["accepted"] == 1 and c["min_only"] == 1 and c["version"] == mr.MINUTES_RULE_VERSION
    c["accepted_ids"] = []; c["accepted"] = 0
    (out / f"{SEASON}__minutes_rule.json").write_text(json.dumps(c))
    assert mr.accepted_ids(s, SEASON, out) == set()                                       # geçerli önbellek kullanılır (yeniden hesaplanmaz)
    # büyük fark → ret
    raw2, s2 = _store(tmp_path / "b", box_shift=4.0)
    assert mr.accepted_ids(s2, SEASON, derived.derived_dir(raw2)) == set()
    assert mr.read_cache(derived.derived_dir(raw2), SEASON)["rejected_by"]["max_diff"] == 1
    # sahada olmayan oyuncuya yazılan olay → ret
    ev = pbp(); ev.loc[ev["personId"] == 15, "personId"] = 15
    off = pd.concat([ev, pd.DataFrame([dict(ev.iloc[0].to_dict(), actionNumber=300, clock="PT01M00.00S", period=4, personId=15)])], ignore_index=True)   # 15 ikinci yarıda sahada değil
    raw3, s3 = _store(tmp_path / "c", pbp_df=off)
    assert mr.accepted_ids(s3, SEASON, derived.derived_dir(raw3)) == set()
    assert mr.read_cache(derived.derived_dir(raw3), SEASON)["rejected_by"] == {"off_court": 1}


def test_pipeline_uses_rule_and_marks_stale_f3_and_rapm_chain(tmp_path):
    raw, s = _store(tmp_path)
    out = derived.derived_dir(raw)
    tm: dict = {}
    segs, games, total = derived._season_segments(raw, SEASON, s, tm)
    assert games == [GID] and tm["accepted_by_minutes_rule"] == 1                         # kural olmadan bu maç elenirdi
    assert derived._season_segments(raw, SEASON, s, extra_games=set())[0] is None         # extra boş verilirse kural uygulanmaz
    # kapsam: kabul edilen maç used_games'e girer ve ayrı görünür
    cov = coverage.season_coverage(s, SEASON, None)
    assert cov["used_games"] == 1 and cov["accepted_by_minutes_rule"] == 1
    # F3 bayat → build_f3 yeniden üretir ve sürümü yazar; RAPM zinciri bayat → build_rapm yeniden
    arch = {p: "Engine" for p in range(10, 30)}
    assert derived.f3_minutes_stale(out, [SEASON], None) == [SEASON]
    r = derived.build_f3(raw, seasons=[SEASON], arch_loader=lambda x: arch)
    assert r["ok"] and r["games"] == 1
    assert derived._read_json(out / "_f3_meta.json")["minutes_rule"] == {SEASON: mr.MINUTES_RULE_VERSION}
    assert derived.f3_minutes_stale(out, [SEASON], derived._read_json(out / "_f3_meta.json")) == []
    derived.build_rapm(raw)
    meta = derived._read_json(out / "_rapm_meta.json")
    assert meta["stats"][SEASON]["accepted_by_minutes_rule"] == 1 and meta["stats"][SEASON]["minutes_rule"] == mr.MINUTES_RULE_VERSION
    assert meta["stats"][SEASON]["games"] == 1 and derived.rapm_minutes_stale(out, [SEASON], meta) == []
    # eski sürümle yazılmış RAPM → bayat sayılır ve ilerleme 'bitmedi' der
    old = json.loads(json.dumps(meta)); old["stats"][SEASON].pop("minutes_rule")
    (out / "_rapm_meta.json").write_text(json.dumps(old))
    assert derived.rapm_minutes_stale(out, [SEASON], old) == [SEASON]
    assert derived.rapm_progress(raw, out)["pending"] == [SEASON]
    assert derived.needs_rebuild(raw) not in (None,)                                      # bir şey bekliyor


def test_interrupted_chain_after_last_affected_season_stays_stale(monkeypatch, tmp_path):
    """2006-07'den sonra kesilen tur: sonraki sezonlar hâlâ bayat; öncekiler ve atlananlar değil."""
    av = ["2002-03", "2006-07", "2007-08", "2008-09", "2009-10"]
    monkeypatch.setattr(mr, "affected", lambda out, seasons: {"2006-07": 342})
    v = mr.MINUTES_RULE_VERSION
    meta = {"seasons_built": av, "seasons_skipped": ["2009-10"], "stats": {"2006-07": {"minutes_rule": v}, "2007-08": {"minutes_rule": v}}}
    assert derived.rapm_minutes_stale(tmp_path, av, meta) == ["2008-09"]
    meta["stats"]["2008-09"] = {"minutes_rule": v}
    assert derived.rapm_minutes_stale(tmp_path, av, meta) == []


def test_health_exposes_minutes_rule_and_coverage(fresh_db, tmp_path, monkeypatch):
    from api import pbp_derive
    raw, s = _store(tmp_path / "h")
    out = derived.derived_dir(raw)
    mr.accepted_ids(s, SEASON, out)
    monkeypatch.setattr(pbp_derive, "pbp_dir", lambda: raw)
    monkeypatch.setattr(pbp_derive, "derived_dir", lambda: out)
    pbp_derive._COV["v"] = None
    h = pbp_derive.health()
    assert h["minutes_rule"]["seasons"][SEASON]["accepted"] == 1 and h["minutes_rule"]["rule"]["max_diff_min"] == 2.5
    cov = pbp_derive._coverage_cached()
    assert cov[SEASON]["accepted_by_minutes_rule"] == 1 and "error" not in cov
