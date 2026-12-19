# -*- coding: utf-8 -*-
"""Big Games / R4 Aynı Tohum Yarışı: imzalı+gizli jeton, aynı tohum = aynı ilk draft adayları, replay doğrulamalı katılımcılar, karşılaştırma."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())
sys.path.insert(0, (ROOT / "tests").as_posix())

import api.arcade_franchise_meta as AFM  # noqa: E402
import api.db as DB  # noqa: E402
from src.arcade import franchise as F  # noqa: E402
from src.arcade import franchise_meta as FM  # noqa: E402
from test_bigg_franchise import _franchise_on, _ref, _U, U, api, drive  # noqa: E402,F401
from test_bigg_franchise_r3 import drive_to  # noqa: E402,F401


def test_yaris_jetonu_imza_gizlilik_sahtecilik():
    code = FM.race_encode("abcdef0123456789", "campaign", "k1")
    assert "abcdef0123456789" not in code and FM.race_decode(code, "k1") == ("abcdef0123456789", "campaign")
    assert FM.race_decode(code, "başka-anahtar") is None                                         # farklı sır → geçersiz
    for bad in (code[:-2] + "AA", "x" + code, code[:20], "", "!!!"):
        assert FM.race_decode(bad, "k1") is None                                                  # oynanmış / kesik / bozuk
    assert FM.race_decode(FM.race_encode("s", "era-90s", "k1"), "k1") == ("s", "era-90s")
    with pytest.raises(ValueError):
        FM.race_encode("s", "daily", "k1")                                                       # günlük yarışılamaz
    assert FM.race_encode("same", "capped", "k1") != FM.race_encode("same", "capped", "k1")      # nonce: her kod farklı, ikisi de geçerli


def test_yaris_akisi_ayni_tohum_dogrulanmis_karsilastirma(api, monkeypatch):
    c, state = api
    c.app.include_router(AFM.router)
    monkeypatch.setattr(F, "SEASONS", 3)                                                        # hızlı test: 3 sezon
    monkeypatch.setattr(AFM, "SECRET_KEY", "race-secret")
    state["uid"] = 1
    j = c.post("/api/arcade/franchise/new").json()
    rid, tok = j["run_id"], j["token"]
    assert c.post(f"/api/arcade/franchise/{rid}/race", json={"token": tok}).status_code == 400         # bitmeden yarış kodu yok
    first_ids = [x["card"]["id"] for x in j["view"]["draft"]["candidates"]]
    v = drive(c, rid, tok, j["view"])
    assert v["phase"] == "finished" and len(v["history"]) == 3
    code = c.post(f"/api/arcade/franchise/{rid}/race", json={"token": tok}).json()["code"]
    assert c.post(f"/api/arcade/franchise/{rid}/race", json={"token": tok}).json()["code"] == code     # aynı koşu aynı kod
    assert v["seed"] not in code
    r0 = c.get(f"/api/arcade/franchise/race/{code}").json()
    assert [p["name"] for p in r0["participants"]] == ["selin"] and r0["participants"][0]["score"] == v["score"] and len(r0["participants"][0]["seasons"]) == 3
    assert c.get("/api/arcade/franchise/race/" + code[:-3] + "xyz").status_code == 404
    assert c.post("/api/arcade/franchise/race/bozuk/start").status_code == 404
    # arkadaş (misafir): aynı kodla aynı tohum → aynı ilk draft adayları; meta kilitleri kapalı
    state["uid"] = None
    g = c.post(f"/api/arcade/franchise/race/{code}/start")
    assert g.status_code == 200
    g = g.json()
    assert [x["card"]["id"] for x in g["view"]["draft"]["candidates"]] == first_ids and g["view"]["coach"] is None
    assert v["seed"] not in json.dumps(g)                                                         # tohum yanıtta yok
    gv = drive(c, g["run_id"], g["token"], g["view"])
    assert gv["phase"] == "finished"
    r1 = c.get(f"/api/arcade/franchise/race/{code}").json()
    assert len(r1["participants"]) == 2 and {p["name"] for p in r1["participants"]} == {"selin", "Guest"}
    assert [p["rank"] for p in r1["participants"]] == [1, 2] and r1["participants"][0]["score"] >= r1["participants"][1]["score"]
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM franchise_races WHERE code=?", (code,)).fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM arcade_runs WHERE game='franchise' AND user_id IS NULL").fetchone()[0] == 0


def test_yaris_sahte_skor_reddi_ve_gunluk_yarisilamaz(api, monkeypatch):
    c, state = api
    c.app.include_router(AFM.router)
    monkeypatch.setattr(F, "SEASONS", 2)
    monkeypatch.setattr(AFM, "SECRET_KEY", "race-secret")
    code = FM.race_encode("tampered0001", "campaign", "race-secret")
    g = c.post(f"/api/arcade/franchise/race/{code}/start").json()
    rid, tok = g["run_id"], g["token"]
    v = drive_to(c, rid, tok, g["view"], lambda v: v["phase"] == "season_end" and v["season"] == 2)
    with DB.get_conn() as conn:
        st = json.loads(conn.execute("SELECT state_json FROM franchise_runs WHERE id=?", (rid,)).fetchone()["state_json"])
        st["score"] += 500
        conn.execute("UPDATE franchise_runs SET state_json=? WHERE id=?", (json.dumps(st), rid))
    bad = c.post(f"/api/arcade/franchise/{rid}/act", json={"token": tok, "action": {"type": "next_season"}})
    assert bad.status_code == 409
    with DB.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM franchise_races").fetchone()[0] == 0
    d = c.post("/api/arcade/franchise/daily/start").json()                                         # günlük koşudan yarış kodu alınamaz
    assert c.post(f"/api/arcade/franchise/{d['run_id']}/race", json={"token": d["token"]}).status_code == 400
