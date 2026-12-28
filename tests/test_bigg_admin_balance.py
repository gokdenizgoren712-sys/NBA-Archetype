# -*- coding: utf-8 -*-
"""Admin › Arcade balance (İŞ-22): sahte franchise_runs/arcade_runs/duel_daily satırlarıyla oranlar, bantlar, bayraklar, yetki, önbellek."""
import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

import api.arcade_admin as AA  # noqa: E402
import api.db as DB  # noqa: E402
from api.auth import get_current_user  # noqa: E402
from api.errors import install  # noqa: E402


@pytest.fixture()
def env(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="bigg_adm_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(1,'a@t','selin','x')")
    AA._CACHE.clear()
    app = FastAPI(); install(app); app.include_router(AA.router)
    who = {"u": {"sub": "1", "role": "admin"}}
    app.dependency_overrides[get_current_user] = lambda: who["u"]
    return TestClient(app), who


def fr_run(rid, mode="campaign", total=10, titles=0, picks=(), finished=1, age_days=0):
    hist = [{"season": i + 1, "title": i < titles} for i in range(total)]
    moves = [{"type": "joker_pick", "id": j} for j in picks] + [{"type": "sim_block"}]
    st = {"mode": mode, "total": total, "history": hist, "moves": moves}
    with DB.get_conn() as c:
        c.execute("INSERT INTO franchise_runs(id,user_id,token_hash,seed,state_json,finished,updated) VALUES(?,?,?,?,?,?,datetime('now',?))",
                  (rid, None, "h", "s", json.dumps(st), finished, f"-{age_days} days"))


def deck(counts):
    return [{"id": f"{g}{i}", "class_group": g} for g, n in counts.items() for i in range(n)]


def duel_row(mode, detail, age_days=0):
    with DB.get_conn() as c:
        c.execute("INSERT INTO arcade_runs(user_id,game,day,mode,score,detail_json,created_at) VALUES(1,'duel','2026-12-20',?,0,?,datetime('now',?))",
                  (mode, json.dumps(detail), f"-{age_days} days"))


def test_yetki_401_403_ve_gecersiz_pencere(env):
    c, who = env
    who["u"] = {"sub": "1", "role": "user"}
    assert c.get("/api/admin/arcade-balance").status_code == 403
    who["u"] = {"sub": "1", "role": "admin"}
    r = c.get("/api/admin/arcade-balance?days=14")
    assert r.status_code == 400 and r.json()["code"] == "arcade.invalid_request"
    c2 = TestClient(next(iter([c.app])))                               # girişsiz: bağımlılık geçersiz kılınmadan 401
    c2.app.dependency_overrides.clear()
    assert c2.get("/api/admin/arcade-balance").status_code == 401


def test_franchise_campaign_oranlar_ve_bayraklar(env):
    c, _ = env
    # 40 koşu: 0 şampiyonluk 24 (%60), 1: 10, 2: 6 → ort 0.55 (bant dışı), 0-oranı %60 (nokta > %45), joker "a" 36/40
    i = 0
    for titles, n in ((0, 24), (1, 10), (2, 6)):
        for _ in range(n):
            fr_run(f"r{i}", titles=titles, picks=("a",) if i < 36 else ("b",))
            i += 1
    fr_run("old", titles=3, age_days=40)                               # pencere dışı
    fr_run("open", finished=0)                                         # bitmemiş
    fr_run("daily1", mode="daily", total=5, picks=("a",))              # 5 sezonluk grup
    f = c.get("/api/admin/arcade-balance?days=7").json()["franchise"]
    cp = f["campaign"]
    assert cp["n"] == 40 and cp["dist"] == {"0": 24, "1": 10, "2": 6, "3+": 0}
    assert cp["titles_mean"] == 0.55 and cp["zero_rate"] == 0.6
    assert cp["flags"] == {"titles": "bad", "zero": "warn"}            # ort. aralığı [1,2]'nin tamamen altında; 0-oranı aralığı %45'i kesiyor
    j = f["jokers"]["campaign"]
    assert j["n"] == 40 and j["top"][0] == {"id": "a", "picks": 36, "rate": 0.9} and j["max_rate"] == 0.9 and j["flag"] == "bad"      # %55 üstü, alt uç da üstünde
    assert f["jokers"]["short"]["n"] == 1 and f["jokers"]["short"]["flag"] == "insufficient" and f["short_runs"] == 1
    assert c.get("/api/admin/arcade-balance?days=30").json()["franchise"]["campaign"]["n"] == 40       # 40 gün önceki 30'da da yok


def test_az_veri_yetersiz_gri(env):
    c, _ = env
    for i in range(5):
        fr_run(f"x{i}", titles=1)
    f = c.get("/api/admin/arcade-balance").json()["franchise"]
    assert f["campaign"]["n"] == 5 and f["campaign"]["flags"] == {"titles": "insufficient", "zero": "insufficient"}


def test_saglikli_dagilim_isaretsiz(env):
    c, _ = env
    titles = [0] * 18 + [1] * 24 + [2] * 12 + [3] * 6                  # ort. 1.1, 0-oranı %30
    picks = ["a"] * 24 + ["b"] * 20 + ["c"] * 16                       # en çok seçilen %40 (< %55)
    for i, (t, p) in enumerate(zip(titles, picks)):
        fr_run(f"h{i}", titles=t, picks=(p,))
    f = c.get("/api/admin/arcade-balance").json()["franchise"]
    assert f["campaign"]["titles_mean"] == 1.1 and f["campaign"]["zero_rate"] == 0.3
    assert f["campaign"]["flags"] == {"titles": "ok", "zero": "ok"} and f["jokers"]["campaign"]["flag"] == "ok"
    assert [x["id"] for x in f["jokers"]["campaign"]["top"]] == ["a", "b", "c"]


def test_duel_kazanma_ve_sinif_yaslanmasi(env):
    c, _ = env
    # vs-AI single: insan 3 taşıyıcı fazla; 40 maç, insan 24 kazanır (taşıyıcıya yaslanan %60)
    for i in range(40):
        duel_row("single-hard", {"winner": 0 if i < 24 else 1, "deck_cards": deck({"carrier": 6, "finisher": 6}), "ai_deck_cards": deck({"carrier": 3, "finisher": 9})})
    # oda: iki oyuncunun satırı aynı maç → tek sayılır
    for side in (0, 1):
        duel_row("room", {"room": "AAAAA", "side": side, "winner": 0, "deck_cards": deck({"defense": 12}), "opp_deck_cards": deck({"system": 12})})
    # daily: arcade_runs'a değil duel_daily'ye (misafir dahil) bakılır
    with DB.get_conn() as cx:
        for i in range(3):
            cx.execute("INSERT INTO duel_daily(day,guest_id,finished,score,detail_json) VALUES('2026-12-20',?,1,5,?)", (f"g{i}", json.dumps({"winner": 0})))
        cx.execute("INSERT INTO duel_daily(day,guest_id,finished) VALUES('2026-12-20','open',0)")
    d = c.get("/api/admin/arcade-balance").json()["duel"]
    m = d["modes"]
    assert m["single"]["n"] == 40 and m["single"]["win_rate"] == 0.6 and m["room"]["n"] == 1 and m["daily"]["n"] == 3 and m["daily"]["flag"] == "insufficient"
    assert m["total_vs_ai"]["n"] == 43
    carrier = d["class_lean"]["carrier"]                               # 40 maçta insan fazla taşıyıcıda → daha çok taşıyan = insan, 24/40 kazandı
    assert carrier["n"] == 40 and carrier["rate"] == 0.6 and carrier["human"]["n"] == 40 and carrier["human"]["rate"] == 0.6
    assert carrier["flag"] == "warn"                                   # nokta 0.60 > 0.55 ama güven aralığı bandı kesiyor
    assert d["class_lean"]["finisher"]["n"] == 40 and d["class_lean"]["finisher"]["rate"] == 0.4      # finisher'ı fazla taşıyan AI idi, o 16/40 kazandı
    assert d["class_lean"]["defense"]["n"] == 1 and d["class_lean"]["defense"]["flag"] == "insufficient"
    assert "DECK composition" in d["note"]


def test_onbellek_10dk(env, monkeypatch):
    c, _ = env
    for i in range(3):
        fr_run(f"c{i}")
    t = {"v": 1000.0}
    monkeypatch.setattr(AA.time, "monotonic", lambda: t["v"])
    first = c.get("/api/admin/arcade-balance").json()
    assert first["cached"] is False and first["franchise"]["campaign"]["n"] == 3
    fr_run("c9")
    t["v"] += 599
    again = c.get("/api/admin/arcade-balance").json()
    assert again["cached"] is True and again["franchise"]["campaign"]["n"] == 3 and again["generated_at"] == first["generated_at"]
    t["v"] += 2
    assert c.get("/api/admin/arcade-balance").json()["franchise"]["campaign"]["n"] == 4
    assert c.get("/api/admin/arcade-balance?days=30").json()["cached"] is False                       # pencere başına ayrı önbellek


def test_wilson_ve_bayrak_kurallari():
    lo, hi = AA.wilson(30, 100)
    assert 0.21 < lo < 0.22 and 0.39 < hi < 0.40 and AA.wilson(0, 0) == (0.0, 1.0)
    assert AA._flag(10, 0.9, 0.5, 1.0, (0, 0.5)) == "insufficient"
    assert AA._flag(100, 0.5, 0.4, 0.6, (0.45, 0.55)) == "ok"
    assert AA._flag(100, 0.6, 0.5, 0.7, (0.45, 0.55)) == "warn"
    assert AA._flag(100, 0.7, 0.6, 0.8, (0.45, 0.55)) == "bad"
