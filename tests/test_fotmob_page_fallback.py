"""FotMob /api/data/* imzasız isteğe 401 verince (2026-12) herkese açık sayfa verisine düşme."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import fetch_fotmob as ff  # noqa: E402


class Resp:
    def __init__(self, status, text="", data=None):
        self.status_code, self.text, self._data = status, text, data

    def json(self):
        return self._data


def _page(props):
    blob = json.dumps({"props": {"pageProps": props}})
    return f'<html><script id="__NEXT_DATA__" type="application/json">{blob}</script></html>'


LEAGUE = {"details": {"id": 47, "name": "Premier League"},
          "fixtures": {"allMatches": [{"id": "1", "status": {"finished": True, "scoreStr": "3 - 0"}}]}}
MATCH = {"general": {"matchId": "5795363"}, "header": {"status": {"scoreStr": "3 - 0"}},
         "content": {"matchFacts": {"events": {}}, "lineup": {}}}


def _fake_get(calls, *, api_status=401):
    def get(url, **kw):
        calls.append(url)
        if "/api/data/" in url:
            return Resp(api_status, data={"x": 1} if api_status == 200 else None)
        if "/leagues/47/overview/" in url:
            return Resp(200, _page(LEAGUE))
        if "/match/5795363" in url:
            return Resp(200, _page(MATCH))
        return Resp(404)
    return get


def test_401_falls_back_to_the_league_page(monkeypatch):
    calls = []
    monkeypatch.setattr(ff.cr, "get", _fake_get(calls))
    data = ff.api("leagues?id=47&season=2026%2F2027")
    assert data["fixtures"]["allMatches"][0]["status"]["scoreStr"] == "3 - 0"
    assert ff.last_status == 200
    assert any("/leagues/47/overview/x?season=2026%2F2027" in c for c in calls)   # sezon sayfaya taşınır


def test_401_falls_back_to_the_match_page_with_the_matchdetails_shape(monkeypatch):
    monkeypatch.setattr(ff.cr, "get", _fake_get([]))
    status, data = ff.fetch("matchDetails?matchId=5795363")
    assert status == 200 and data["header"]["status"]["scoreStr"] == "3 - 0"
    assert "matchFacts" in data["content"] and "lineup" in data["content"]


def test_working_api_is_used_as_is_and_no_page_is_fetched(monkeypatch):
    calls = []
    monkeypatch.setattr(ff.cr, "get", _fake_get(calls, api_status=200))
    assert ff.fetch("leagues?id=47")[1] == {"x": 1}
    assert len(calls) == 1


def test_page_without_data_keeps_the_401_visible(monkeypatch):
    monkeypatch.setattr(ff.cr, "get", lambda url, **kw: Resp(401) if "/api/" in url else Resp(200, "<html></html>"))
    assert ff.fetch("leagues?id=47") == (401, None)
    assert ff.api("leagues?id=47") is None and ff.last_status == 401        # sync-health nedeni görsün
    assert ff.fetch("teams?id=1") == (401, None)                           # sayfa karşılığı olmayan yol


def test_page_status_is_recorded_so_sync_health_can_tell_why(monkeypatch):
    # Sayfa 403 (IP engeli): API 401 + sayfa 403 ayrı görünür
    monkeypatch.setattr(ff.cr, "get", lambda url, **kw: Resp(401) if "/api/" in url else Resp(403))
    ff.fetch("leagues?id=47")
    assert (ff.last_status, ff.last_page_status) == (401, "403")
    # 200 ama gömülü veri yok (bot sınaması sayfası)
    monkeypatch.setattr(ff.cr, "get", lambda url, **kw: Resp(401) if "/api/" in url else Resp(200, "<html>challenge</html>"))
    ff.fetch("leagues?id=47")
    assert ff.last_page_status == "200 no_next_data"
    # API 200 ise sayfa hiç denenmez
    monkeypatch.setattr(ff.cr, "get", lambda url, **kw: Resp(200, data={"ok": 1}))
    ff.fetch("leagues?id=47")
    assert ff.last_page_status is None


def test_football_error_message_carries_the_page_status(monkeypatch):
    import pytest
    from src import rankit_sync as rs
    monkeypatch.setattr(ff.cr, "get", lambda url, **kw: Resp(401) if "/api/" in url else Resp(403))
    monkeypatch.setattr(ff.time, "sleep", lambda s: None)
    monkeypatch.setattr(rs, "FOOTBALL_LEAGUES", {"premier-league": (47, "Premier League", "ENG", "league")})
    with pytest.raises(RuntimeError) as err:
        rs.sync_football("2026-27")
    assert "last response: 401; page: 403" in str(err.value)


def test_german_super_cup_name_from_fotmob_passes_the_name_check():
    # FotMob id 8924'ün adı "Super Cup" (GER): ad doğrulaması her turda atlıyordu
    from api import rankit_competitions as rc
    assert rc.name_matches(rc.BY_KEY["dfl-supercup"], "Super Cup")
    assert rc.name_matches(rc.BY_KEY["dfl-supercup"], "DFL-Supercup")
    assert not rc.name_matches(rc.BY_KEY["dfl-supercup"], "Community Shield")
