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
        c.execute("INSERT OR IGNORE INTO users(id,email,username,hashed_password) VALUES(9003,'fa3@x.io','fa3','x')")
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
    assert r.status_code == 424 and "sk-test" not in r.text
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
        assert client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"}).status_code == 424
    assert "status=529" in caplog.text and "overloaded_error" in caplog.text and "sk-test-secret-123" not in caplog.text


# ── Paylaşılan lig ──────────────────────────────────────────────────────────

def as_user(env, uid):
    env["id"] = uid


def league_with_code(client, env):
    as_user(env, 9001)
    lid = seeded_league(client)
    code = client.get(f"/api/fantasy-assistant/leagues/{lid}").json()["league"]["invite_code"]
    return lid, code


def join(client, code):
    return client.post("/api/fantasy-assistant/leagues/join", json={"code": code})


def team_ids(client, lid):
    return {t["name"]: t["id"] for t in client.get(f"/api/fantasy-assistant/leagues/{lid}").json()["teams"]}


def test_non_member_gets_404_everywhere_and_cannot_see_code(client, env, monkeypatch):
    fake = use(monkeypatch, FakeClient())
    lid, code = league_with_code(client, env)
    as_user(env, 9002)
    base = "/api/fantasy-assistant"
    assert client.get(f"{base}/leagues/{lid}").status_code == 404
    assert client.get(f"{base}/leagues").json()["leagues"] == []
    assert client.delete(f"{base}/leagues/{lid}").status_code == 404
    assert client.delete(f"{base}/leagues/{lid}/teams/1").status_code == 404
    assert client.post(f"{base}/leagues/{lid}/invite").status_code == 404
    assert client.put(f"{base}/leagues/{lid}/my-team", json={"team_id": None}).status_code == 404
    assert client.put(f"{base}/leagues/{lid}/team", json={"name": "X", "players": []}).status_code == 404
    assert client.post(f"{base}/chat", json={"league_id": lid, "message": "hi"}).status_code == 404
    assert shot(client, lid).status_code == 404 and fake.calls == []


def test_join_with_code_lists_league_with_role_and_members(client, env):
    lid, code = league_with_code(client, env)
    assert len(code) >= 10
    as_user(env, 9002)
    r = join(client, code)
    assert r.status_code == 200 and r.json()["id"] == lid and r.json()["role"] == "member"
    assert join(client, code).status_code == 200                                   # idempotent
    j = client.get(f"/api/fantasy-assistant/leagues/{lid}").json()
    assert "invite_code" not in j["league"] and [m["role"] for m in j["members"]] == ["owner", "member"]
    assert len(j["teams"]) == 2
    assert client.get("/api/fantasy-assistant/leagues").json()["leagues"][0]["role"] == "member"
    assert join(client, "nope-nope-nope").status_code == 404


def test_revoked_and_rotated_codes_stop_working(client, env):
    lid, code = league_with_code(client, env)
    new = client.post(f"/api/fantasy-assistant/leagues/{lid}/invite").json()["invite_code"]
    assert new != code
    as_user(env, 9002)
    assert join(client, code).status_code == 404 and join(client, new).status_code == 200
    as_user(env, 9001)
    assert client.delete(f"/api/fantasy-assistant/leagues/{lid}/invite").status_code == 200
    as_user(env, 9003)
    assert join(client, new).status_code == 404


def test_two_members_same_rosters_separate_chat_context(client, env, monkeypatch):
    fake = use(monkeypatch, FakeClient(reply({"answer": "a"}, usage(i=10)), reply({"answer": "b"}, usage(i=10)), reply({"answer": "c"}, usage(i=10))))
    lid, code = league_with_code(client, env)
    ids = team_ids(client, lid)
    assert client.put(f"/api/fantasy-assistant/leagues/{lid}/my-team", json={"team_id": ids["Mine"]}).status_code == 200
    as_user(env, 9002)
    join(client, code)
    # takımını seçmemiş üye → 409, model çağrılmaz
    assert client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi"}).status_code == 409 and fake.calls == []
    assert client.put(f"/api/fantasy-assistant/leagues/{lid}/my-team", json={"team_id": ids["Rival"]}).status_code == 200
    for uid in (9001, 9002):
        as_user(env, uid)
        assert client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi",
                                                                "history": [{"role": "user", "content": f"private-{uid}"}]}).status_code == 200
    mine = [json.loads(c["system"][-1]["text"].split("CONTEXT:\n")[1])["my_team"]["name"] for c in fake.calls]
    assert mine == ["Mine", "Rival"]
    assert "private-9001" not in json.dumps(fake.calls[1]["messages"]) and "private-9002" in json.dumps(fake.calls[1]["messages"])
    with DB.get_conn() as c:                                                       # kota yükleyen/soran kişiye
        assert {r[0]: r[1] for r in c.execute("SELECT user_id, COUNT(*) FROM llm_usage WHERE kind='chat' GROUP BY user_id")} == {9001: 1, 9002: 1}


def test_claiming_a_taken_team_conflicts_and_changes_nothing(client, env):
    lid, code = league_with_code(client, env)
    ids = team_ids(client, lid)
    base = f"/api/fantasy-assistant/leagues/{lid}"
    assert client.put(f"{base}/my-team", json={"team_id": ids["Mine"]}).status_code == 200
    as_user(env, 9002)
    join(client, code)
    assert client.put(f"{base}/my-team", json={"team_id": ids["Mine"]}).status_code == 409
    r = client.put(f"{base}/team", json={"team_id": ids["Mine"], "name": "Hijack", "is_mine": True, "players": [{"raw_name": "Kevin Durant"}]})
    assert r.status_code == 409
    t = {x["id"]: x for x in client.get(base).json()["teams"]}[ids["Mine"]]
    assert t["name"] == "Mine" and len(t["players"]) == 5 and t["claimed_by"] == "fa1" and not t["is_mine"]
    assert client.put(f"{base}/my-team", json={"team_id": 99999}).status_code == 404
    # sahiplenen bırakınca başkası alabilir
    as_user(env, 9001)
    client.put(f"{base}/my-team", json={"team_id": None})
    as_user(env, 9002)
    assert client.put(f"{base}/my-team", json={"team_id": ids["Mine"]}).status_code == 200


def test_members_edit_rosters_and_updates_are_attributed(client, env):
    lid, code = league_with_code(client, env)
    as_user(env, 9002)
    join(client, code)
    r = client.put(f"/api/fantasy-assistant/leagues/{lid}/team", json={"name": "Third", "players": [{"raw_name": "Trae Young"}]})
    assert r.status_code == 200
    t = {x["name"]: x for x in r.json()["teams"]}["Third"]
    assert t["updated_by"] == "fa2" and t["updated_at"].endswith("Z")
    ids = team_ids(client, lid)
    r = client.put(f"/api/fantasy-assistant/leagues/{lid}/team", json={"team_id": ids["Rival"], "name": "Rival", "players": [{"raw_name": "Kevin Durant"}]})
    assert {x["name"]: x for x in r.json()["teams"]}["Rival"]["updated_by"] == "fa2"


def test_owner_only_delete_and_invite(client, env):
    lid, code = league_with_code(client, env)
    ids = team_ids(client, lid)
    as_user(env, 9002)
    join(client, code)
    base = f"/api/fantasy-assistant/leagues/{lid}"
    assert client.delete(base).status_code == 403
    assert client.delete(f"{base}/teams/{ids['Rival']}").status_code == 403
    assert client.post(f"{base}/invite").status_code == 403 and client.delete(f"{base}/invite").status_code == 403
    as_user(env, 9001)
    client.put(f"{base}/my-team", json={"team_id": ids["Rival"]})
    assert client.delete(f"{base}/teams/{ids['Rival']}").status_code == 200
    assert client.get(base).json()["league"]["my_team_id"] is None                    # sahiplenilen takım silinince bırakılır
    assert client.delete(base).status_code == 200
    as_user(env, 9002)
    assert client.get(base).status_code == 404


def test_legacy_migration_is_idempotent_and_does_not_resurrect(env):
    with DB.get_conn() as c:
        lid = c.execute("INSERT INTO fa_leagues (user_id,name,platform,scoring) VALUES (9001,'Old','espn','9-cat')").lastrowid
        t1 = c.execute("INSERT INTO fa_teams (league_id,name,is_mine) VALUES (?,?,0)", (lid, "A")).lastrowid
        t2 = c.execute("INSERT INTO fa_teams (league_id,name,is_mine) VALUES (?,?,1)", (lid, "B")).lastrowid
        c.commit()
    DB.init_db(); DB.init_db()
    with DB.get_conn() as c:
        rows = c.execute("SELECT user_id, role, my_team_id FROM fa_league_members WHERE league_id=?", (lid,)).fetchall()
        assert [tuple(r) for r in rows] == [(9001, "owner", t2)]
        c.execute("UPDATE fa_league_members SET my_team_id=NULL WHERE league_id=?", (lid,)); c.commit()
    DB.init_db()
    with DB.get_conn() as c:
        assert c.execute("SELECT my_team_id FROM fa_league_members WHERE league_id=?", (lid,)).fetchone()[0] is None


# ── Takas motoru: kabul edilebilirlik + araçlar ─────────────────────────────

from src.fantasy_assistant import trades  # noqa: E402


def trade_pool() -> pd.DataFrame:
    """40 oyunculu havuz + POS_GROUP + iki kategori Z sütunu (BLK/PTS) — ihtiyaç ayarı ve odak testleri için."""
    n = 40
    names = ["Nikola Jokić", "Luka Dončić", "Jayson Tatum", "Shai Gilgeous-Alexander", "Kevin Durant", "Anthony Davis", "Devin Booker",
             "Bam Adebayo", "Tyrese Haliburton", "Jalen Brunson", "Trae Young", "Scoot Henderson"] + [f"Player {i}" for i in range(12, n)]
    df = pd.DataFrame({"PLAYER_ID": range(1, n + 1), "PLAYER_NAME": names, "TEAM": "XXX", "ELIGIBLE": ["C" if i % 3 == 0 else "PG,SG" for i in range(n)],
                       "POS_GROUP": ["C" if i % 3 == 0 else "G" for i in range(n)], "ARCHETYPE": "Engine",
                       "VALUE": [10 - 0.25 * i for i in range(n)], "RANK": range(1, n + 1)})
    df["Z_BLK"] = [2.0 if i % 3 == 0 else -0.5 for i in range(n)]
    df["Z_PTS"] = [1.0] * n
    return df


def desk(rosters=None, mine=1, cats=("BLK", "PTS")):
    df = trade_pool()
    rosters = rosters or {1: [1, 4, 7, 10, 13, 16, 19], 2: [2, 5, 8, 11, 14, 17, 20], 3: [3, 6, 9, 12, 15, 18, 21]}
    return trades.TradeDesk(df, rosters, {1: "Mine", 2: "Rival", 3: "Third"}, mine, list(cats))


def test_acceptance_labels_and_probability_monotonic():
    assert trades.acceptance_label(trades.accept_prob(0.2)) == "likely"
    assert trades.acceptance_label(trades.accept_prob(-0.05)) == "possible"
    assert trades.acceptance_label(trades.accept_prob(-0.12)) == "long shot"
    assert trades.acceptance_label(trades.accept_prob(-0.5)) == "unlikely"
    assert trades.accept_prob(-0.1) < trades.accept_prob(0.0) < trades.accept_prob(0.1)


def test_lopsided_trade_is_evaluated_unlikely_and_never_proposed():
    d = desk()
    r = d.evaluate(["Jalen Brunson"], ["Luka Dončić"])                  # sıra-10 oyuncu için sıra-2 yıldız: rakip çok kaybeder
    assert r["my_gain"] > trades.MIN_GAIN and r["partner_gain"] < -0.15
    assert r["acceptance"] == "unlikely" and "warning" in r
    cands = d.candidates(50)
    assert cands and all(c["acceptance"] != "unlikely" and c["my_gain"] >= trades.MIN_GAIN and c["partner_gain"] > -0.2 for c in cands)
    assert not any(c["give"][0]["name"] == "Jalen Brunson" and len(c["give"]) == 1 and any(p["name"] == "Luka Dončić" for p in c["get"]) for c in cands)


def test_evaluate_trade_two_sided_scores_names_and_errors():
    d = desk()
    r = d.evaluate(["jalen brunson"], ["kevin durant"], "rival")             # küçük harf + aksansız + takım adı
    assert {"my_gain", "partner_gain", "accept_prob", "acceptance", "verdict_for_user", "user_weak_categories", "partner_weak_categories"} <= r.keys()
    assert r["partner"] == "Rival" and r["give"][0]["name"] == "Jalen Brunson" and r["get"][0]["name"] == "Kevin Durant"
    # eşleşmeyen isim → kullanıcıya sorulacak öneriler
    e = d.evaluate(["Jalen Brunson"], ["Jokiq"])
    assert "error" in e and "Nikola Jokić" in e["did_you_mean"]
    assert "not on the user's team" in d.evaluate(["Luka Dončić"], ["Kevin Durant"])["error"]
    assert "free agent" in d.evaluate(["Jalen Brunson"], ["Player 30"])["error"]
    assert "not Third" in d.evaluate(["Jalen Brunson"], ["Luka Dončić"], "third")["error"]
    assert "one team" in d.evaluate(["Jalen Brunson"], ["Luka Dončić", "Jayson Tatum"])["error"]


def test_find_trades_constraints():
    d = desk()
    t = d.find(target="Luka Dončić")
    assert t["trades"] and all(any(p["name"] == "Luka Dončić" for p in x["get"]) for x in t["trades"])
    assert all(x["acceptance"] != "unlikely" for x in t["trades"])
    t = d.find(partner_team="Third")
    assert t["trades"] and {x["partner"] for x in t["trades"]} == {"Third"}
    t = d.find(give_player="Booker")
    assert t["trades"] and all(any(p["name"] == "Devin Booker" for p in x["give"]) for x in t["trades"])
    d = desk({1: [2, 3, 5, 6, 8, 9, 11], 2: [1, 4, 7, 10, 13, 16, 19], 3: [12, 14, 15, 17, 18, 20, 21]})   # C'ler rakipte
    c = d._enumerate(None, None, None, "C")
    assert c and all(any("C" in str(p["pos"]).split(",") for p in x["get"]) for x in c)
    b = d._enumerate(None, None, None, "BLK")                             # kategori odağı: alınanlardan biri BLK'de güçlü (Z≥0.75)
    assert b and all(any(d.d.at[p["player_id"], "Z_BLK"] >= 0.75 for p in x["get"]) for x in b)
    assert "error" in d.find(target="Zzzz Qqqq") and "error" in d.find(partner_team="Nope")
    assert "error" in d.find(target="Luka Dončić")                        # kendi oyuncun hedef olamaz
    assert "error" in d.find(target="Player 35")                           # serbest oyuncu: takas değil


def test_need_adjustment_prefers_weak_category_without_big_swings():
    d = desk({1: [1, 4, 7, 10, 13, 16, 19], 2: [3, 6, 9, 12, 15, 18, 21], 3: [2, 5, 8, 11, 14, 17, 20]})
    pid = 3                                                                # C (BLK güçlü)
    m = [d.mult(k, pid) for k in (1, 2, 3)]
    assert all(trades.MULT_LO <= x <= trades.MULT_HI for x in m)


def test_candidates_shape_includes_both_sides():
    for x in desk().candidates(10):
        assert {"my_gain", "partner_gain", "acceptance", "accept_prob", "gain", "give", "get", "partner"} <= x.keys()
        assert x["gain"] == x["my_gain"]


def tool_reply(tid, name, args, u=None):
    blk = SimpleNamespace(type="tool_use", id=tid, name=name, input=args)
    return SimpleNamespace(content=[blk], usage=u or usage(i=100, o=20), stop_reason="tool_use")


def test_tool_loop_evaluate_trade_then_answer(client, monkeypatch):
    fake = use(monkeypatch, FakeClient(
        tool_reply("t1", "evaluate_trade", {"give": ["Nikola Jokic"], "get": ["Luka Doncic"], "partner_team": "Rival"}, usage(i=3000, o=40, cw=2900)),
        reply({"answer": "That one is a long shot."}, usage(i=3200, o=60, cr=2900))))
    lid = seeded_league(client)
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "Would Rival do Jokic for Doncic?"})
    assert r.status_code == 200 and r.json()["answer"] == "That one is a long shot."
    first, second = fake.calls
    assert [t["name"] for t in first["tools"]] == ["evaluate_trade", "find_trades"] and "tool_choice" not in first
    msgs = second["messages"]
    assert msgs[-2]["role"] == "assistant" and msgs[-2]["content"][0]["type"] == "tool_use"
    tr = msgs[-1]["content"][0]
    assert tr["type"] == "tool_result" and tr["tool_use_id"] == "t1"
    res = json.loads(tr["content"])
    assert res["partner"] == "Rival" and "partner_gain" in res and "acceptance" in res
    assert first["system"][-1]["cache_control"] == {"type": "ephemeral"} and second["system"] == first["system"]
    with DB.get_conn() as c:
        rows = c.execute("SELECT counts, cache_read_tokens FROM llm_usage WHERE kind='chat' ORDER BY id").fetchall()
        assert [tuple(x) for x in rows] == [(1, 0), (0, 2900)]               # iki çağrı faturalanır, yalnız ilki kota sayar
    assert r.json()["user_quota_left"]["chat"] == 99


def test_tool_loop_is_capped_and_last_call_has_no_tools(client, monkeypatch):
    calls = [tool_reply(f"t{i}", "find_trades", {"target_player": "Luka Doncic"}) for i in range(5)]
    fake = use(monkeypatch, FakeClient(*calls[:3], reply({"answer": "done"}, usage(i=10))))
    lid = seeded_league(client)
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "ideas?"})
    assert r.status_code == 200 and r.json()["answer"] == "done"
    assert len(fake.calls) == llm.MAX_TOOL_ROUNDS + 1
    assert fake.calls[-1]["tool_choice"] == {"type": "none"} and all("tool_choice" not in c for c in fake.calls[:-1])


def test_tool_loop_stops_on_budget_gate_between_calls(client, monkeypatch):
    fake = use(monkeypatch, FakeClient(tool_reply("t1", "find_trades", {}), reply({"answer": "x"}, usage(i=10))))
    lid = seeded_league(client)
    real = fa.budget.check
    n = {"c": 0}

    def check(conn, uid, kind, now=None, quota=True):
        n["c"] += 1
        return real(conn, uid, kind, now, quota) if n["c"] == 1 else fa.budget.Decision(False, "day_limit", fa.budget.DAY_MSG)
    monkeypatch.setattr(fa.budget, "check", check)
    r = client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "ideas?"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "day_limit" and len(fake.calls) == 1


def test_run_tool_never_raises_and_unknown_tool_errors():
    d = desk()
    assert "error" in trades.run_tool(d, "nope", {})
    assert "error" in trades.run_tool(d, "evaluate_trade", {"give": [], "get": []})
    assert "error" in trades.run_tool(d, "evaluate_trade", "garbage")
    assert "trades" in trades.run_tool(d, "find_trades", {"position_or_category": "BLK"})


# ── Dil (lang) ──────────────────────────────────────────────────────────────

def _chat(client, lid, **extra):
    return client.post("/api/fantasy-assistant/chat", json={"league_id": lid, "message": "hi", **extra})


def test_chat_lang_tr_adds_turkish_instruction_and_separate_cache_prefix(client, monkeypatch):
    fake = use(monkeypatch, FakeClient(reply({"answer": "Tamam"}, usage(i=10)), reply({"answer": "OK"}, usage(i=10))))
    lid = seeded_league(client)
    assert _chat(client, lid, lang="tr").json()["answer"] == "Tamam"
    assert _chat(client, lid).status_code == 200
    tr_sys, en_sys = fake.calls[0]["system"][0]["text"], fake.calls[1]["system"][0]["text"]
    assert "Answer in Turkish (natural, casual 'sen' tone; keep player names, stat abbreviations and archetype names in English)" in tr_sys
    assert "plain English" in en_sys and "Turkish" not in en_sys and "{STYLE}" not in tr_sys + en_sys
    assert tr_sys != en_sys and fake.calls[0]["system"][1] == fake.calls[1]["system"][1]        # bağlam bloğu (önbellek noktası) aynı


def test_chat_unknown_or_missing_lang_falls_back_to_english(client, monkeypatch):
    fake = use(monkeypatch, FakeClient(*[reply({"answer": "x"}, usage(i=10)) for _ in range(4)]))
    lid = seeded_league(client)
    for extra in ({}, {"lang": "fr"}, {"lang": ""}, {"lang": "TR-extra"}):
        assert _chat(client, lid, **extra).status_code == 200
    texts = [c["system"][0]["text"] for c in fake.calls]
    assert all("plain English" in x for x in texts[:3]) and "Turkish" in texts[3]               # "TR-extra" → "tr" (ilk 2 harf, küçük harf)
    assert llm.norm_lang("fr") == "en" and llm.norm_lang(None) == "en" and llm.norm_lang("tr") == "tr"


def test_empty_answer_fallback_is_localized(client, monkeypatch):
    use(monkeypatch, FakeClient(reply({"answer": ""}, usage(i=10)), reply({"answer": ""}, usage(i=10))))
    lid = seeded_league(client)
    assert "please try rephrasing" in _chat(client, lid).json()["answer"]
    assert "Bir cevap oluşturamadım" in _chat(client, lid, lang="tr").json()["answer"]
