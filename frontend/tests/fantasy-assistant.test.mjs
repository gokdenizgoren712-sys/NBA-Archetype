import test from "node:test";
import assert from "node:assert/strict";
import { safeNextPath } from "../src/lib/safeNext.js";
import {
  AssistantError, HISTORY_LIMIT, draftToPayload, isComingSoon, nearLimit, parseDetail, quotaText, trimHistory,
  unmatchedCount, validateImage, joinCodeFromSearch, inviteUrl, updatedText, assistantNext, yahooReturn, sqlUtc, syncedText, importSummary, connectFromSearch, yahooLoginPath,
} from "../src/lib/fantasyAssistant.js";

test("coming soon only when the server says configured=false", () => {
  assert.equal(isComingSoon(null), false);
  assert.equal(isComingSoon({ configured: true }), false);
  assert.equal(isComingSoon({ configured: false }), true);
});

test("429 detail object keeps server message and code", () => {
  const e = parseDetail(429, { code: "month_limit", message: "limit — it resets on the 1st" });
  assert.ok(e instanceof AssistantError);
  assert.equal(e.code, "month_limit");
  assert.match(e.message, /resets on the 1st/);
});

test("503 and plain errors map to readable messages", () => {
  assert.equal(parseDetail(503, "assistant not configured").code, "not_configured");
  assert.equal(parseDetail(404, "League not found").message, "League not found");
  assert.match(parseDetail(500, undefined).message, /500/);
  const g = parseDetail(502, undefined);
  assert.equal(g.code, "gateway");
  assert.match(g.message, /didn't answer \(502\).*try again/);
  assert.equal(parseDetail(502, "Yahoo sent data we couldn't read yet.").message, "Yahoo sent data we couldn't read yet.");
});

test("quota text and near-limit", () => {
  assert.equal(quotaText(null), "");
  assert.match(quotaText({ chat: 99, screenshot: 20 }), /99 chat messages · 20 screenshots/);
  assert.equal(nearLimit({ month_spend_pct: 91 }), true);
  assert.equal(nearLimit({ month_spend_pct: 40 }), false);
});

test("image validation", () => {
  assert.match(validateImage(null), /Choose/);
  assert.match(validateImage({ type: "application/pdf", size: 10 }), /PNG/);
  assert.match(validateImage({ type: "image/png", size: 6 * 1024 * 1024 }), /too large/);
  assert.equal(validateImage({ type: "image/jpeg", size: 1000 }), "");
});

test("draft payload: trims, drops blanks, edited rows lose their old id", () => {
  const body = draftToPayload({
    name: " Mine ", isMine: true,
    players: [
      { raw_name: " Nikola Jokic ", player_id: 1, edited: false },
      { raw_name: "Lukaa Doncic", player_id: 2, edited: true },
      { raw_name: "  ", player_id: null, edited: true },
      { raw_name: "Mystery", player_id: null },
    ],
  });
  assert.equal(body.name, "Mine");
  assert.equal(body.is_mine, true);
  assert.deepEqual(body.players, [
    { raw_name: "Nikola Jokic", player_id: 1 },
    { raw_name: "Lukaa Doncic", player_id: null },
    { raw_name: "Mystery", player_id: null },
  ]);
  assert.equal(unmatchedCount([{ player_id: 1 }, { player_id: null }]), 1);
});

test("history is capped to the last N clean messages", () => {
  const msgs = Array.from({ length: 12 }, (_, i) => ({ role: i % 2 ? "assistant" : "user", content: `m${i}`, extra: 1 }));
  msgs.push({ role: "assistant", content: "boom", error: true });
  const h = trimHistory(msgs);
  assert.equal(h.length, HISTORY_LIMIT);
  assert.deepEqual(Object.keys(h[0]), ["role", "content"]);
  assert.equal(h.at(-1).content, "m11");
});

test("join code comes only from a well-formed ?join= param", () => {
  assert.equal(joinCodeFromSearch("?join=abcDEF123_-x"), "abcDEF123_-x");
  assert.equal(joinCodeFromSearch("?foo=1"), "");
  assert.equal(joinCodeFromSearch("?join=<script>"), "");
  assert.equal(joinCodeFromSearch("?join=ab"), "");
});

test("invite url points at the assistant page with the code", () => {
  assert.equal(inviteUrl("https://x.io", "abc_DEF-123456"), "https://x.io/basketball/fantasy/league-assistant?join=abc_DEF-123456");
  assert.equal(inviteUrl("https://x.io", null), "");
});

test("updatedText: relative time and author", () => {
  const now = Date.parse("2026-12-10T12:00:00Z");
  assert.equal(updatedText({ updated_at: "2026-12-08T12:00:00Z", updated_by: "ali" }, now), "updated 2 days ago by ali");
  assert.equal(updatedText({ updated_at: "2026-12-10T11:59:30Z" }, now), "updated just now");
  assert.equal(updatedText({ updated_at: "2026-12-10T09:00:00Z", updated_by: "b" }, now), "updated 3 hours ago by b");
  assert.equal(updatedText({ updated_at: null }, now), "");
});

test("assistantNext carries a valid join code and is always a safe in-site path", () => {
  assert.equal(assistantNext(""), "/basketball/fantasy/league-assistant");
  assert.equal(assistantNext("abc_DEF-123456"), "/basketball/fantasy/league-assistant?join=abc_DEF-123456");
  assert.equal(assistantNext("", true), "/basketball/fantasy/league-assistant?connect=yahoo");
  assert.equal(assistantNext("abc_DEF-123456", true), "/basketball/fantasy/league-assistant?join=abc_DEF-123456&connect=yahoo");
  for (const bad of ["//evil.com", "/\\evil", "http://x", "<s>", "a b", "ab"]) {
    const n = assistantNext(bad);
    assert.equal(n, "/basketball/fantasy/league-assistant", bad);
    assert.equal(safeNextPath(n), n);
  }
  assert.equal(safeNextPath(assistantNext("abc_DEF-123456")), assistantNext("abc_DEF-123456"));
  // login'e giden next açık yönlendirme olamaz
  for (const evil of ["//evil.com/league-assistant", "https://evil.com", "/\\evil.com"]) assert.equal(safeNextPath(evil), null);
});

test("yahooReturn maps callback params to readable messages", () => {
  assert.equal(yahooReturn("?yahoo=connected").kind, "ok");
  assert.match(yahooReturn("?yahoo=error&reason=denied").message, /didn't allow/);
  assert.match(yahooReturn("?yahoo=error&reason=weird").message, /couldn't connect/);
  assert.equal(yahooReturn("?join=abc"), null);
  assert.equal(yahooReturn(""), null);
});

test("syncedText formats server UTC timestamps", () => {
  const now = Date.parse("2026-12-10T12:00:00Z");
  assert.equal(sqlUtc("2026-12-10 09:00:00"), "2026-12-10T09:00:00Z");
  assert.equal(syncedText("2026-12-10 09:00:00", now), "synced 3 hours ago");
  assert.equal(syncedText("2026-12-10 11:59:30", now), "synced just now");
  assert.equal(syncedText("2026-12-08 12:00:00", now), "synced 2 days ago");
  assert.equal(syncedText(null, now), "never synced");
});

test("importSummary lists unmatched players and warnings", () => {
  const out = importSummary({ teams: 12, players: 156, unmatched: [{ name: "A B" }, { name: "C D" }], warnings: ["Custom scoring categories — valued as the standard 9-cat format."] });
  assert.equal(out[0], "12 teams · 156 players read from Yahoo.");
  assert.match(out[1], /2 players couldn't be matched: A B, C D/);
  assert.match(out[2], /Custom scoring/);
  assert.deepEqual(importSummary({ skipped: true }), ["Already up to date — synced a moment ago."]);
  assert.deepEqual(importSummary(null), []);
});

test("yahoo return-to: login path carries a safe next that auto-starts the Yahoo consent", () => {
  const p = yahooLoginPath();
  assert.equal(p, "/login?next=%2Fbasketball%2Ffantasy%2Fleague-assistant%3Fconnect%3Dyahoo");
  assert.equal(safeNextPath(decodeURIComponent(p.split("next=")[1])), "/basketball/fantasy/league-assistant?connect=yahoo");
  assert.equal(connectFromSearch("?connect=yahoo"), true);
  assert.equal(connectFromSearch("?connect=other"), false);
  assert.equal(connectFromSearch(""), false);
  assert.match(yahooReturn("?yahoo=error&reason=in_use").message, /already connected to another/);
});
