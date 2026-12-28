# -*- coding: utf-8 -*-
"""Big Games hata kodları (İŞ-21): motor `ec`/`params` ↔ api/error_codes.json tutarlılığı + uçlarda `code` eklenirken `detail` AYNEN kalır."""
import ast
import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

import api.arcade as AR  # noqa: E402
import api.arcade_rooms as ARR  # noqa: E402
import api.db as DB  # noqa: E402
from api.auth import get_optional_user  # noqa: E402
from api.errors import install  # noqa: E402
from src.arcade import cards as C  # noqa: E402
from src.arcade import franchise as F  # noqa: E402
from src.arcade import match as M  # noqa: E402
from src.arcade import rooms as rm  # noqa: E402

CODES = json.loads((ROOT / "api" / "error_codes.json").read_text(encoding="utf-8"))
ERR_CLASSES = {"MatchError", "DuelError", "FranchiseError", "RoomError"}
EC_POS = {"MatchError": 1, "DuelError": 2, "FranchiseError": 2, "RoomError": 2}      # ec'nin konumsal sırası


def _engine_calls():
    out = []
    for f in sorted((ROOT / "src" / "arcade").glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call):
                continue
            name = getattr(n.func, "attr", None) or getattr(n.func, "id", None)
            if name not in ERR_CLASSES:
                continue
            ec = next((k.value for k in n.keywords if k.arg == "ec"), None)
            if ec is None and len(n.args) > EC_POS[name]:
                ec = n.args[EC_POS[name]]
            params = next((k.value for k in n.keywords if k.arg == "params"), None)
            if params is None and len(n.args) > EC_POS[name] + 1:
                params = n.args[EC_POS[name] + 1]
            out.append((f.name, n.lineno, name, ec, params))
    return out


def test_motor_ec_kodlari_sozlukte_ve_params_ayni():
    seen = 0
    for fname, line, name, ec, params in _engine_calls():
        if not isinstance(ec, ast.Constant) or not isinstance(ec.value, str) or "." not in ec.value:
            continue                                   # ec'siz (başka oyunlar) ya da dinamik (e.ec geçişi)
        seen += 1
        assert ec.value in CODES, f"{fname}:{line} {name}: kod sözlükte yok: {ec.value}"
        keys = {k.value for k in params.keys} if isinstance(params, ast.Dict) else set()
        assert keys == set(CODES[ec.value]["params"]), f"{fname}:{line} {ec.value}: {sorted(keys)} != {CODES[ec.value]['params']}"
    assert seen > 80


def test_franchise_motoru_her_hatasi_kodlu():
    for fname, line, name, ec, _ in _engine_calls():
        if fname == "franchise.py" and name == "FranchiseError":
            assert ec is not None, f"franchise.py:{line} kodsuz FranchiseError"


def test_match_hatalari_kod_tasir_ve_metin_ayni():
    with pytest.raises(M.MatchError) as e:
        M.validate_deck([])
    assert str(e.value) == f"Deck must have {M.DECK_SIZE} cards" and e.value.ec == "duel.deck_size" and e.value.params == {"size": M.DECK_SIZE}


def test_oda_hatasi_karesi_ecode_ve_params():
    e = rm.RoomError("Need at least 2 players", "not_enough_players", "room.not_enough_players", {"min": 2})
    assert ARR._frame(e) == {"t": "error", "code": "not_enough_players", "message": "Need at least 2 players", "ecode": "room.not_enough_players", "params": {"min": 2}}
    assert ARR._frame(rm.RoomError("x", "bad_move")) == {"t": "error", "code": "bad_move", "message": "x"}      # kodsuz: eski biçim


@pytest.fixture()
def client(monkeypatch):
    path = Path(tempfile.mkdtemp(prefix="bigg_err_")) / "t.db"
    monkeypatch.setattr(DB, "DB_PATH", path)
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("INSERT INTO users(id,email,username,hashed_password) VALUES(1,'a@t','selin','x')")
    monkeypatch.setenv("FRANCHISE_ENABLED", "1")
    monkeypatch.setattr(C, "card_by_id", lambda i: None)
    monkeypatch.setattr(AR, "_duel_pool", lambda season: ("2025-26", []))
    monkeypatch.setattr(AR, "_DUELS", __import__("src.arcade.duel", fromlist=["Store"]).Store())
    monkeypatch.setattr(AR, "_FR_HITS", {})
    app = FastAPI(); install(app)
    app.include_router(AR.router)
    app.include_router(ARR.router)
    state = {"uid": None}
    app.dependency_overrides[get_optional_user] = lambda: ({"sub": str(state["uid"])} if state["uid"] else None)
    ARR.CONNS.clear(); ARR._CREATE_HITS.clear()
    with TestClient(app) as c:
        yield c, state


def _chk(r, status, code, detail, params=None):
    assert r.status_code == status, r.text
    b = r.json()
    assert b["code"] == code and b["detail"] == detail and b.get("params") == params, b


def test_duel_uclari_kod_ekler_detail_ayni(client, monkeypatch):
    c, _ = client
    ids = [f"zz{i}" for i in range(12)]
    _chk(c.post("/api/arcade/duel/single", json={"deck": ids, "level": "easy"}), 404, "cards.unknown_card", "Unknown card 'zz0'", {"card_id": "zz0"})
    _chk(c.post("/api/arcade/duel/single", json={"deck": ids, "level": "nightmare"}), 422, "duel.unknown_level", "Unknown level 'nightmare'", {"level": "nightmare"})
    monkeypatch.setattr(C, "card_by_id", lambda i: {"id": "same", "player_id": 1, "salary": 1})        # 12 kez aynı kart → motor MatchError
    _chk(c.post("/api/arcade/duel/single", json={"deck": ids, "level": "easy"}), 400, "duel.duplicate_card", "Duplicate card")
    _chk(c.get("/api/arcade/duel/single/nope"), 404, "duel.match_not_found", "Match not found")


def test_duel_hata_donusumu_kod_tasir():
    from src.arcade.duel import DuelError
    r = AR._duel_err(DuelError("Not your turn", 400, "duel.not_your_turn"))
    assert (r.status_code, r.code, r.detail, r.params) == (400, "duel.not_your_turn", "Not your turn", {})
    r = AR._duel_err(DuelError("legacy", 409))                       # kodsuz: genel kod, detail aynen
    assert (r.status_code, r.code, r.detail) == (409, "arcade.invalid_request", "legacy")


def test_franchise_eylem_hatasi_detail_nesnesi_korunur(client, monkeypatch):
    c, state = client
    with DB.get_conn() as conn:
        conn.execute("INSERT INTO franchise_runs(id,user_id,token_hash,seed,state_json) VALUES('r1',1,'h','s','{}')")
    state["uid"] = 1

    def boom(U, st, action):
        raise F.FranchiseError("Make your decision first", "pending_decision", ec="franchise.pending_decision")
    monkeypatch.setattr(F, "act", boom)
    monkeypatch.setattr(F, "_universe", lambda: {})
    r = c.post("/api/arcade/franchise/r1/act", json={"action": {"type": "sim_block"}})
    assert r.status_code == 400
    b = r.json()
    assert b["detail"] == {"code": "pending_decision", "message": "Make your decision first"} and b["code"] == "franchise.pending_decision" and "params" not in b

    def boom2(U, st, action):
        raise F.FranchiseError("Your roster is full (9). Release a player first", "roster_full", ec="franchise.roster_full", params={"max": 9})
    monkeypatch.setattr(F, "act", boom2)
    b = c.post("/api/arcade/franchise/r1/act", json={"action": {"type": "sign"}}).json()
    assert b["code"] == "franchise.roster_full" and b["params"] == {"max": 9} and b["detail"]["message"].startswith("Your roster is full")


def test_franchise_new_ve_meta_kodlari(client):
    c, _ = client
    _chk(c.post("/api/arcade/franchise/new", json={"mode": "daily"}), 400, "franchise.use_daily_endpoint", "Use the daily challenge endpoint")
    _chk(c.post("/api/arcade/franchise/new", json={"mode": "bogus"}), 422, "franchise.unknown_mode", "Unknown mode")


def test_oda_http_ve_ws_hatalari(client):
    c, _ = client
    r = c.post("/api/arcade/rooms", json={"game": "bogus"})
    assert r.status_code == 422
    b = r.json()
    assert b["detail"]["code"] == "unknown_game" and b["code"] == "arcade.unknown_game" and b["params"] == {"game": "bogus"}
    host = c.post("/api/arcade/rooms", json={"game": "card-duel", "nickname": "Host"}).json()
    with c.websocket_connect(f"/api/arcade/ws/{host['code']}?token={host['token']}") as ws:
        while ws.receive_json()["t"] != "state":
            pass
        ws.send_json({"t": "start"})
        m = ws.receive_json()
        while m["t"] != "error":
            m = ws.receive_json()
        assert m["code"] == "not_enough_players" and m["ecode"] == "room.not_enough_players" and m["params"] == {"min": 2}
        ws.send_text("not json")
        m = ws.receive_json()
        while m["t"] != "error":
            m = ws.receive_json()
        assert m["code"] == "bad_message" and m["ecode"] == "room.bad_message"
    with c.websocket_connect(f"/api/arcade/ws/{host['code']}?token=nope") as ws:
        m = ws.receive_json()
        assert m["code"] == "bad_token" and m["ecode"] == "room.bad_token"
