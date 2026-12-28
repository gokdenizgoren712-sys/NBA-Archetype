"""/ads.txt ve /app-ads.txt: kimlik yokken 404 (index.html değil), varken Google'ın beklediği tek satır."""
import pytest


@pytest.fixture()
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from api import main
    monkeypatch.delenv("ADS_PUBLISHER_ID", raising=False)
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.mark.parametrize("path", ["/ads.txt", "/app-ads.txt"])
def test_missing_or_bad_id_is_404(client, monkeypatch, path):
    assert client.get(path).status_code == 404
    monkeypatch.setenv("ADS_PUBLISHER_ID", "pub-12\ngoogle.com, x")
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/ads.txt", "/app-ads.txt"])
@pytest.mark.parametrize("value", ["pub-1234567890123456", "ca-pub-1234567890123456"])
def test_line(client, monkeypatch, path, value):
    monkeypatch.setenv("ADS_PUBLISHER_ID", value)
    r = client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert r.text == "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n"
