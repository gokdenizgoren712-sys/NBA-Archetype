# -*- coding: utf-8 -*-
"""Fantasy Assistant: fiyat/bütçe/kota mantığı, isim eşleştirme, aday üretimi ve API (Anthropic istemcisi MOCK)."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from api.main import app  # noqa: E402
import api.db as DB  # noqa: E402
from api import fantasy_assistant as fa  # noqa: E402
from api.auth import get_current_user, get_optional_user  # noqa: E402
from src.fantasy_assistant import budget, candidates, llm  # noqa: E402
from src.fantasy_assistant.matching import NameIndex, norm  # noqa: E402
from src.fantasy_assistant.pricing import HAIKU, SONNET, usage_tokens, usd_cost  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


# ── yardımcılar ─────────────────────────────────────────────────────────────

def pool_df() -> pd.DataFrame:
    names = ["Nikola Jokić", "Luka Dončić", "Jayson Tatum", "Jaren Jackson Jr.", "Shai Gilgeous-Alexander",
             "Kevin Durant", "Anthony Davis", "Devin Booker", "Bam Adebayo", "Tyrese Haliburton",
             "Jalen Brunson", "Trae Young", "Scoot Henderson", "Free Agent One", "Free Agent Two"]
    return pd.DataFrame({"PLAYER_ID": range(1, len(names) + 1), "PLAYER_NAME": names, "TEAM": "XXX",
                         "ELIGIBLE": "G", "ARCHETYPE": "Engine", "VALUE": [9 - 0.6 * i for i in range(len(names))],
                         "RANK": range(1, len(names) + 1)})


def usage(i=0, o=0, cr=0, cw=0):
    return SimpleNamespace(input_tokens=i, output_tokens=o, cache_read_input_tokens=cr, cache_creation_input_tokens=cw)


def reply(payload: dict, u):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(payload))], usage=u)


class FakeClient:
    """messages.create(**kw): sırayla verilen yanıtları döndürür, çağrıları kaydeder."""

    def __init__(self, *responses):
        self.calls, self._r = [], list(responses)
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        return self._r.pop(0)


@pytest.fixture(autouse=True)
def env(monkeypatch):
    DB.init_db()
    with DB.get_conn() as c:
        c.execute("DELETE FROM llm_usage"); c.execute("DELETE FROM fa_leagues")
        c.execute("INSERT OR IGNORE INTO users(id,email,username,hashed_password) VALUES(9001,'fa1@x.io','fa1','x')")
        c.execute("INSERT OR IGNORE INTO users(id,email,username,hashed_password) VALUES(9002,'fa2@x.io','fa2','x')")
        c.commit()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret-123")
    monkeypatch.setenv("MONTHLY_BUDGET_USD", "40")
    for k in ("FA_CHAT_QUOTA", "FA_SCREENSHOT_QUOTA"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(fa, "_pool_df", lambda scoring: pool_df())
    monkeypatch.setattr(fa, "_ideas_fn", lambda df, scoring: (lambda r, m: (_ for _ in ()).throw(RuntimeError("no logs"))))
    from api import main as api_main
    api_main._RL.clear()                       # IP başına hız sınırı kovası testler arası PAYLAŞILIR; bırakma
    who = {"id": 9001}
    app.dependency_overrides[get_current_user] = lambda: {"sub": str(who["id"]), "role": "user"}
    app.dependency_overrides[get_optional_user] = lambda: {"sub": str(who["id"]), "role": "user"}
    yield who
    app.dependency_overrides.pop(get_current_user, None)      # yalnız kendi override'larımız (diğer modüllerinkine dokunma)
    app.dependency_overrides.pop(get_optional_user, None)
    api_main._RL.clear()


@pytest.fixture
def client():
    return TestClient(app)


def use(monkeypatch, fake):
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    return fake


def new_league(client, scoring="9-cat"):
    return client.post("/api/fantasy-assistant/leagues", json={"name": "L", "platform": "espn", "scoring": scoring}).json()["id"]


def spend(usd, when=NOW, user=9001, kind="chat", counts=1):
    with DB.get_conn() as c:
        c.execute("INSERT INTO llm_usage(user_id,kind,model,usd,counts,created_at) VALUES(?,?,?,?,?,?)",
                  (user, kind, SONNET, usd, counts, when.strftime("%Y-%m-%d %H:%M:%S")))
        c.commit()


# ── fiyat ───────────────────────────────────────────────────────────────────

def test_pricing_constants_and_cost():
    assert usd_cost(HAIKU, {"input": 1_000_000, "output": 1_000_000, "cache_read": 0, "cache_write": 0}) == pytest.approx(0.60)
    assert usd_cost(SONNET, {"input": 1_000_000, "output": 1_000_000, "cache_read": 1_000_000, "cache_write": 0}) == pytest.approx(12.10)
    assert usd_cost("bilinmeyen", {"input": 1_000_000, "output": 0, "cache_read": 0, "cache_write": 0}) == pytest.approx(2.0)


def test_usage_tokens_tolerates_missing_and_dict():
    assert usage_tokens(SimpleNamespace(input_tokens=5, output_tokens=None))["output"] == 0
    assert usage_tokens({"input_tokens": 7, "cache_read_input_tokens": 3})["cache_read"] == 3


# ── bütçe / kota ────────────────────────────────────────────────────────────

def test_monthly_stop_at_95_percent():
    with DB.get_conn() as c:
        early = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)   # bugünün günlük sınırına girmesin
        spend(37.9, when=early)                               # %94.75
        assert budget.check(c, 9001, "chat", NOW).ok
        spend(0.2, when=early)                                # %95.25
        d = budget.check(c, 9001, "chat", NOW)
        assert (d.ok, d.code) == (False, "month_limit") and "resets on the 1st" in d.message


def test_daily_cap_is_budget_over_15_and_resets():
    day_cap = 40 / 15
    with DB.get_conn() as c:
        spend(day_cap - 0.01)
        assert budget.check(c, 9001, "chat", NOW).ok
        spend(0.02)
        assert budget.check(c, 9001, "chat", NOW).code == "day_limit"
        assert budget.check(c, 9001, "chat", datetime(2026, 12, 16, 1, tzinfo=timezone.utc)).ok   # ertesi gün


def test_month_rollover_resets_spend_and_quota():
    last_month = datetime(2026, 11, 30, 23, tzinfo=timezone.utc)
    with DB.get_conn() as c:
        for _ in range(100):
            spend(0.0, when=last_month)
        spend(39.0, when=last_month)
        assert budget.check(c, 9001, "chat", NOW).ok and budget.month_spend_pct(c, NOW) == 0


def test_user_quota_chat_100_screenshot_20_and_env(monkeypatch):
    with DB.get_conn() as c:
        for _ in range(100):
            spend(0.0, kind="chat")
        assert budget.check(c, 9001, "chat", NOW).code == "user_quota"
        assert budget.check(c, 9001, "screenshot", NOW).ok
        assert budget.check(c, 9002, "chat", NOW).ok          # başka kullanıcı etkilenmez
        monkeypatch.setenv("FA_CHAT_QUOTA", "101")
        assert budget.check(c, 9001, "chat", NOW).ok
        monkeypatch.setenv("FA_SCREENSHOT_QUOTA", "2")
        spend(0.0, kind="screenshot"); spend(0.0, kind="screenshot")
        assert budget.check(c, 9001, "screenshot", NOW).code == "user_quota"
        assert budget.user_quota_left(c, 9001, NOW) == {"chat": 1, "screenshot": 0}


def test_retry_rows_do_not_count_toward_quota():
    with DB.get_conn() as c:
        spend(0.0, kind="screenshot"); spend(0.0, kind="screenshot", counts=0)
        assert budget.user_used(c, 9001, "screenshot", NOW) == 1


def test_budget_env_default_and_zero_blocks(monkeypatch):
    monkeypatch.delenv("MONTHLY_BUDGET_USD")
    assert budget.monthly_budget() == 40.0
    monkeypatch.setenv("MONTHLY_BUDGET_USD", "0")
    with DB.get_conn() as c:
        assert budget.check(c, 9001, "chat", NOW).code == "month_limit"


# ── isim eşleştirme ─────────────────────────────────────────────────────────

def test_name_matching():
    idx = NameIndex(zip(pool_df()["PLAYER_ID"], pool_df()["PLAYER_NAME"]))
    assert idx.match("nikola jokic")[0] == 1                  # aksan + küçük harf
    assert idx.match("LUKA DONCIC")[0] == 2
    assert idx.match("Jaren Jackson")[0] == 4                 # Jr. eki
    assert idx.match("Jackson, Jaren")[0] == 4                # "Soyad, Ad"
    assert idx.match("J. Tatum")[0] == 3                      # baş harf + soyad
    assert idx.match("Shai Gilgeous Alexander")[0] == 5       # tire
    assert idx.match("Jayson Tatim")[0] == 3                  # küçük OCR hatası
    assert idx.match("Totally Unknown Guy")[0] is None
    assert idx.match("")[0] is None
    assert norm("Dončić") == "doncic"


def test_ambiguous_initial_is_not_guessed():
    idx = NameIndex([(1, "John Smith"), (2, "Jake Smith")])
    assert idx.match("J. Smith")[0] is None


# ── adaylar ─────────────────────────────────────────────────────────────────

def test_waiver_excludes_all_rostered_and_suggests_drop():
    df = pool_df()
    rosters = {1: [1, 2, 3, 4], 2: [5, 6, 7, 8], 3: [9, 10, 11, 12]}
    w = candidates.waiver_ranking(df, rosters, [9, 10, 11, 12], limit=5)
    ids = [x["player_id"] for x in w]
    assert not set(ids) & {p for r in rosters.values() for p in r}
    assert ids == sorted(ids) and w[0]["drop"]["player_id"] == 12 and w[0]["gain"] is not None


def test_fallback_trade_candidates_shape():
    df = pool_df()
    rosters = {1: [1, 3, 5, 7, 9, 13], 2: [2, 4, 6, 8, 10, 14]}
    t = candidates.trade_candidates(df, rosters, 1, {1: "Me", 2: "Them"})
    for x in t:
        assert x["partner"] == "Them" and x["gain"] >= candidates.MIN_GAIN
        assert all(p["player_id"] in rosters[1] for p in x["give"]) and all(p["player_id"] in rosters[2] for p in x["get"])


def test_format_key():
    assert candidates.format_key("Points") == "yahoo_h2h_points"
    assert candidates.format_key("9-cat") == "yahoo_h2h_9cat"
    assert candidates.format_key("roto") == "yahoo_roto_9cat"


# ── API: 503 + status ───────────────────────────────────────────────────────

def test_unconfigured_returns_503_and_status_ok_without_key_leak(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    st = client.get("/api/fantasy-assistant/status")
    assert st.status_code == 200 and st.json()["configured"] is False
    for method, url, kw in [("get", "/leagues", {}), ("post", "/leagues", {"json": {"name": "x"}}),
                            ("post", "/chat", {"json": {"league_id": 1, "message": "hi"}}),
                            ("post", "/screenshot", {"data": {"league_id": "1"}, "files": {"file": ("a.png", PNG, "image/png")}})]:
        r = getattr(client, method)("/api/fantasy-assistant" + url, **kw)
        assert r.status_code == 503 and "not configured" in r.json()["detail"], url


def test_status_configured_never_returns_key(client):
    st = client.get("/api/fantasy-assistant/status")
    j = st.json()
    assert j["configured"] is True and set(j) == {"configured", "month_spend_pct", "user_quota_left", "models"}
    assert j["models"] == {"screenshot": HAIKU, "chat": SONNET}
    assert "sk-test" not in st.text and j["user_quota_left"] == {"chat": 100, "screenshot": 20}


# ── API: ekran görüntüsü ────────────────────────────────────────────────────

SHOT_OK = {"team_name": "Hoop Dreams", "players": ["Nikola Jokic", "Luka Doncic", "J. Tatum"]}


def shot(client, lid, data=PNG, ctype="image/png"):
    return client.post("/api/fantasy-assistant/screenshot", data={"league_id": str(lid)}, files={"file": ("s.png", data, ctype)})


def test_screenshot_draft_haiku_no_retry_and_billing(client, monkeypatch):
    fake = use(monkeypatch, FakeClient(reply(SHOT_OK, usage(i=2000, o=300))))
    lid = new_league(client)
    r = shot(client, lid)
    assert r.status_code == 200
    j = r.json()
    assert j["is_draft"] and j["model"] == HAIKU and not j["retried"] and j["match_rate"] == 1.0
    assert [p["player_id"] for p in j["players"]] == [1, 2, 3]
    assert len(fake.calls) == 1 and fake.calls[0]["model"] == HAIKU
    assert fake.calls[0]["output_config"]["format"]["type"] == "json_schema"
    assert j["user_quota_left"]["screenshot"] == 19
    with DB.get_conn() as c:
        row = c.execute("SELECT * FROM llm_usage").fetchone()
        assert row["usd"] == pytest.approx(2000 * 0.10 / 1e6 + 300 * 0.50 / 1e6) and row["kind"] == "screenshot"
        assert c.execute("SELECT COUNT(*) FROM fa_roster").fetchone()[0] == 0     # taslak kaydedilmez


def test_screenshot_low_match_retries_once_with_sonnet_and_does_not_double_count(client, monkeypatch):
    bad = {"team_name": "T", "players": ["Zzz Qqq", "Xxx Yyy", "Nikola Jokic"]}
    fake = use(monkeypatch, FakeClient(reply(bad, usage(i=1000, o=100)), reply(SHOT_OK, usage(i=1000, o=100))))
    lid = new_league(client)
    j = shot(client, lid).json()
    assert j["retried"] and j["model"] == SONNET and j["match_rate"] == 1.0
    assert [c["model"] for c in fake.calls] == [HAIKU, SONNET]
    assert j["user_quota_left"]["screenshot"] == 19                              # tek istek = tek kota
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0] == 2


def test_screenshot_unreadable_returns_clear_422_and_does_not_use_quota(client, monkeypatch):
    empty = {"team_name": "", "players": []}
    fake = use(monkeypatch, FakeClient(reply(empty, usage(i=500, o=20)), reply(empty, usage(i=500, o=20))))
    lid = new_league(client)
    r = shot(client, lid)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "unreadable"
    assert "sharper, full-screen capture" in r.json()["detail"]["message"]
    assert [c["model"] for c in fake.calls] == [HAIKU, SONNET]
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0] == 2            # harcama kaydı kalır
        assert c.execute("SELECT COUNT(*) FROM llm_usage WHERE counts=1").fetchone()[0] == 0   # kota sayılmaz
    use(monkeypatch, FakeClient(reply(SHOT_OK, usage(i=10))))
    assert shot(client, lid).json()["user_quota_left"]["screenshot"] == 19


def test_screenshot_retry_keeps_better_draft(client, monkeypatch):
    worse = {"team_name": "T", "players": ["Nobody Here"]}
    use(monkeypatch, FakeClient(reply(SHOT_OK | {"players": ["Nikola Jokic", "Nope Nope", "Zed Zed"]}, usage(i=10)), reply(worse, usage(i=10))))
    j = shot(client, new_league(client)).json()
    assert j["retried"] and j["model"] == HAIKU and j["players"][0]["player_id"] == 1


def test_screenshot_rejects_non_images_and_big_files(client, monkeypatch):
    fake = use(monkeypatch, FakeClient())
    lid = new_league(client)
    assert shot(client, lid, data=b"not an image at all", ctype="image/png").status_code == 422
    assert shot(client, lid, data=PNG + b"0" * (llm.MAX_IMAGE_BYTES + 5)).status_code == 413
    assert fake.calls == []


def test_screenshot_blocked_when_month_limit_no_api_call(client, monkeypatch):
    fake = use(monkeypatch, FakeClient())
    lid = new_league(client)
    spend(38.5, when=datetime.now(timezone.utc))
    r = shot(client, lid)
    assert r.status_code == 429 and r.json()["detail"]["code"] == "month_limit"
    assert "resets on the 1st" in r.json()["detail"]["message"] and fake.calls == []


def test_screenshot_quota_exhausted(client, monkeypatch):
    fake = use(monkeypatch, FakeClient())
    monkeypatch.setenv("FA_SCREENSHOT_QUOTA", "0")
    r = shot(client, new_league(client))
    assert r.status_code == 429 and r.json()["detail"]["code"] == "user_quota" and fake.calls == []


# ── API: kadro kaydı (PUT) + izolasyon ──────────────────────────────────────

def put_team(client, lid, name, players, mine=False, team_id=None):
    return client.put(f"/api/fantasy-assistant/leagues/{lid}/team",
                      json={"name": name, "is_mine": mine, "team_id": team_id, "players": players})


def test_put_team_rematches_dedups_and_single_mine(client):
    lid = new_league(client)
    r = put_team(client, lid, "Mine", [{"raw_name": "nikola jokic"}, {"raw_name": "Nikola Jokić", "player_id": 1}, {"raw_name": "Mystery Man"}], mine=True)
    assert r.status_code == 200
    t = r.json()["teams"][0]
    assert [p["player_id"] for p in t["players"]] == [1, None] and t["is_mine"]
    put_team(client, lid, "Rival", [{"raw_name": "Luka Doncic"}], mine=True)
    teams = client.get(f"/api/fantasy-assistant/leagues/{lid}").json()["teams"]
    assert sum(t["is_mine"] for t in teams) == 1 and next(t for t in teams if t["is_mine"])["name"] == "Rival"
    put_team(client, lid, "rival", [{"raw_name": "Kevin Durant"}])                  # aynı ad → günceller
    assert len(client.get(f"/api/fantasy-assistant/leagues/{lid}").json()["teams"]) == 2
    assert put_team(client, lid, "X", [{"raw_name": "A", "player_id": 99999}]).status_code == 422


def test_other_users_cannot_see_or_edit_league(client, env):
    lid = new_league(client)
    env["id"] = 9002
    assert client.get(f"/api/fantasy-assistant/leagues/{lid}").status_code == 404
    assert put_team(client, lid, "x", []).status_code == 404
    assert client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"}).status_code == 404


# ── API: sohbet ─────────────────────────────────────────────────────────────

def seeded_league(client):
    lid = new_league(client)
    put_team(client, lid, "Mine", [{"raw_name": n} for n in ["Nikola Jokic", "Jayson Tatum", "Anthony Davis", "Bam Adebayo", "Trae Young"]], mine=True)
    put_team(client, lid, "Rival", [{"raw_name": n} for n in ["Luka Doncic", "Kevin Durant", "Devin Booker", "Jalen Brunson"]])
    return lid


def test_chat_sends_compact_context_cached_system_low_effort_and_bills(client, monkeypatch):
    fake = use(monkeypatch, FakeClient(reply({"answer": "Pick Free Agent One."}, usage(i=900, o=80, cr=1200, cw=0))))
    lid = seeded_league(client)
    hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(14)]
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "Best waiver pickup?", "history": hist})
    assert r.status_code == 200 and r.json()["answer"] == "Pick Free Agent One."
    kw = fake.calls[0]
    assert kw["model"] == SONNET and kw["output_config"]["effort"] == "low"
    assert kw["system"][-1]["cache_control"] == {"type": "ephemeral"} and kw["system"][-1]["text"].startswith("CONTEXT:\n")
    assert len(kw["messages"]) == llm.HISTORY_LIMIT + 1 and kw["messages"][-1]["role"] == "user"
    assert kw["messages"][-1]["content"] == "QUESTION: Best waiver pickup?"
    ctx = json.loads(kw["system"][-1]["text"].split("CONTEXT:\n")[1])
    assert ctx["my_team"]["name"] == "Mine" and len(ctx["my_team"]["players"]) == 5
    names = {p["name"] for p in ctx["waiver_candidates"]}
    rostered = {"Nikola Jokić", "Jayson Tatum", "Anthony Davis", "Bam Adebayo", "Trae Young", "Luka Dončić", "Kevin Durant", "Devin Booker", "Jalen Brunson"}
    assert names and not names & rostered
    with DB.get_conn() as c:
        row = c.execute("SELECT * FROM llm_usage WHERE kind='chat'").fetchone()
        assert row["usd"] == pytest.approx((900 * 2 + 80 * 10 + 1200 * 0.10) / 1e6)
        assert (row["cache_read_tokens"], row["model"]) == (1200, SONNET)
    assert r.json()["user_quota_left"]["chat"] == 99


def test_chat_needs_my_team(client, monkeypatch):
    use(monkeypatch, FakeClient())
    lid = new_league(client)
    put_team(client, lid, "Rival", [{"raw_name": "Kevin Durant"}])
    assert client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"}).status_code == 409


def test_chat_blocked_by_daily_and_monthly_limits_without_api_call(client, monkeypatch):
    fake = use(monkeypatch, FakeClient())
    lid = seeded_league(client)
    spend(40 / 15 + 0.01, when=datetime.now(timezone.utc))
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "day_limit"
    with DB.get_conn() as c:
        c.execute("DELETE FROM llm_usage"); c.commit()
    spend(38.1, when=datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=1))
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"})
    assert r.status_code == 429 and "resets on the 1st" in r.json()["detail"]["message"]
    assert fake.calls == []


def test_llm_failure_is_502_without_leaking_and_bills_nothing(client, monkeypatch):
    class Boom:
        messages = SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(RuntimeError("sk-test-secret-123 exploded")))
    use(monkeypatch, Boom())
    lid = seeded_league(client)
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"})
    assert r.status_code == 502 and "sk-test" not in r.text
    with DB.get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0] == 0


def test_describe_error_has_status_and_api_message_but_never_the_key():
    class APIErr(Exception):
        status_code = 400
        body = {"type": "error", "error": {"type": "invalid_request_error", "message": "bad sk-test-secret-123 value"}}
    s = llm.describe_error(APIErr("x"))
    assert "status=400" in s and "invalid_request_error" in s and "bad" in s
    assert "sk-test-secret-123" not in s and "sk-ant-abcdefghij" not in llm.describe_error(RuntimeError("sk-ant-abcdefghij"))


def test_llm_failure_log_carries_status_without_key(client, monkeypatch, caplog):
    class Err(Exception):
        status_code = 529
        body = {"error": {"type": "overloaded_error", "message": "Overloaded sk-test-secret-123"}}
    use(monkeypatch, SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(Err("x")))))
    lid = seeded_league(client)
    with caplog.at_level("WARNING", logger="fantasy_assistant"):
        assert client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"}).status_code == 502
    assert "status=529" in caplog.text and "overloaded_error" in caplog.text and "sk-test-secret-123" not in caplog.text
