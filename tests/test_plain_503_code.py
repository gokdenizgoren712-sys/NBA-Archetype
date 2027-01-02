"""Kodsuz 503 siteyi bakım ekranına düşürüyordu: uçların 503'ü kod taşır, gerçek bakım taşımaz."""
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.errors import NOT_READY, api_error, install


def _client():
    app = FastAPI()
    install(app)

    @app.get("/plain")
    def plain():
        raise HTTPException(503, "No games yet", headers={"Retry-After": "5"})

    @app.get("/coded")
    def coded():
        raise api_error(503, "history.no_data", "x")

    @app.get("/other")
    def other():
        raise HTTPException(404, "gone")
    return TestClient(app)


def test_plain_503_gets_a_code_and_keeps_its_text():
    r = _client().get("/plain")
    assert r.status_code == 503 and r.json() == {"detail": "No games yet", "code": NOT_READY} and r.headers["retry-after"] == "5"


def test_other_errors_are_untouched():
    c = _client()
    assert c.get("/coded").json()["code"] == "history.no_data"
    assert c.get("/other").json() == {"detail": "gone"}


def test_real_fantasy_endpoint_and_real_maintenance(monkeypatch, tmp_path):
    from api import main
    from api import fantasy_adp
    c = TestClient(main.app)
    monkeypatch.setattr(fantasy_adp, "GAMELOGS", tmp_path / "yok.parquet")
    r = c.get("/api/fantasy/adp-compare")
    assert r.status_code == 503 and r.json()["code"] == NOT_READY
    monkeypatch.setattr(main, "_maintenance", lambda: (True, 60))
    m = c.get("/api/fantasy/adp-compare")
    assert m.status_code == 503 and "code" not in m.json()
