# -*- coding: utf-8 -*-
"""Big Games / kart API'si: GET /api/arcade/cards(/{id}) (sentetik kartlarla)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import arcade as AR
from src.arcade import cards as C
from tests.test_bigg_cards import synth


@pytest.fixture()
def client(monkeypatch, tmp_path):
    cs = C.make_cards(synth(300), "2020-21", False)
    monkeypatch.setattr(C, "build_cards", lambda s: cs if s == "2020-21" else [])
    monkeypatch.setattr(C, "card_by_id", lambda i: next((c for c in cs if c["id"] == i), None))
    app = FastAPI(); app.include_router(AR.router)
    return TestClient(app), cs


def test_endpoint(client):
    tc, cs = client
    r = tc.get("/api/arcade/cards", params={"season": "2020-21", "limit": 5})
    assert r.status_code == 200 and len(r.json()["cards"]) == 5 and r.json()["total"] == len(cs)
    r = tc.get("/api/arcade/cards", params={"season": "2020-21", "rarity": "star", "class_group": "defense"})
    assert r.status_code == 200 and all(c["rarity"] == "star" and c["class_group"] == "defense" for c in r.json()["cards"])
    assert tc.get("/api/arcade/cards", params={"season": "1900-01"}).status_code == 404
    assert tc.get("/api/arcade/cards", params={"season": "2020-21", "rarity": "x"}).status_code == 422
    assert tc.get(f"/api/arcade/cards/{cs[0]['id']}").json()["id"] == cs[0]["id"]
    assert tc.get("/api/arcade/cards/1:2020-21").status_code == 404
