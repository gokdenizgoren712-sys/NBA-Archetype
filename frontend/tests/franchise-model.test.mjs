import { test } from "node:test";
import assert from "node:assert/strict";
import {
  resultLabel, seasonMap, runSummary, standingsRows, blockSummary, progressPct, teamMap, bracketColumns, userSeries,
  initialDraft, draftReducer, initialBoard, boardReducer, boardCheck, boardLayout, keptOf, parseSavedRun, agingRow,
} from "../src/game/franchise/franchiseModel.js";

const hist = (season, o = {}) => ({ season, record: [50, 32], champion: 3, champion_name: "Red Mesa Tides", made_playoffs: true, rounds_won: 1, title: false, points: 15, ...o });

test("result labels cover title, miss and each exit round", () => {
  assert.equal(resultLabel(hist(1, { title: true, rounds_won: 4 })), "Champions");
  assert.equal(resultLabel(hist(1, { made_playoffs: false, rounds_won: 0 })), "Missed playoffs");
  assert.deepEqual([0, 1, 2, 3].map((n) => resultLabel(hist(1, { rounds_won: n }))), ["Lost in round 1", "Lost in round 2", "Lost in conference finals", "Lost in the finals"]);
  assert.equal(resultLabel(null), "");
});

test("season map: done / current / future with results; dense list works for mobile too", () => {
  const view = { seasons: 5, season: 3, phase: "regular", history: [hist(1, { title: true, points: 100 }), hist(2)] };
  const m = seasonMap(view);
  assert.deepEqual(m.map((x) => x.status), ["done", "done", "current", "future", "future"]);
  assert.equal(m[0].label, "Champions"); assert.equal(m[0].points, 100); assert.deepEqual(m[1].record, [50, 32]);
  assert.equal(seasonMap({ seasons: 5, season: 5, phase: "finished", history: [] }).filter((x) => x.status === "current").length, 0);
  assert.equal(seasonMap(null).length, 5);
});

test("run summary totals and title count", () => {
  const s = runSummary({ score: 130, history: [hist(1, { title: true, points: 100 }), hist(2, { points: 30, rounds_won: 2 })] });
  assert.equal(s.total, 130); assert.equal(s.titles, 1); assert.equal(s.rows[1].label, "Lost in conference finals"); assert.equal(s.rows[0].record, "50–32");
});

test("standings keep server order, add rank, games-back, own-team flag and the playoff line", () => {
  const st = Array.from({ length: 20 }, (_, i) => ({ team: i, name: `T${i}`, w: 60 - i * 2, l: 22 + i * 2, you: i === 5 }));
  const rows = standingsRows(st);
  assert.equal(rows[0].gb, 0); assert.equal(rows[1].gb, 2); assert.equal(rows[5].you, true);
  assert.equal(rows.filter((r) => r.playoff).length, 16); assert.equal(rows.find((r) => r.line).rank, 16); assert.equal(rows[19].playoff, false);
  assert.deepEqual(standingsRows([]), []);
});

test("block summary and progress", () => {
  const b = blockSummary([{ day: 1, opp: 4, won: true, pts: [101, 95] }, { day: 2, opp: 9, won: false, pts: [88, 90] }], { 4: "Tides" });
  assert.equal(b.record, "1–1"); assert.equal(b.games[0].line, "W 101–95 vs Tides"); assert.equal(b.games[1].line, "L 88–90 vs #9");
  assert.equal(progressPct({ day: 41, games: 82 }), 50); assert.equal(progressPct(null), 0);
  assert.deepEqual(Object.keys(teamMap({ standings: [{ team: 0 }, { team: 7 }] })), ["0", "7"]);
});

test("bracket columns: current round pending, future placeholders, played rounds keep results", () => {
  const bracket = [0, 15, 7, 8, 4, 11, 3, 12, 5, 10, 2, 13, 6, 9, 1, 14];
  let cols = bracketColumns({ round: 1, bracket, rounds: [], out: false });
  assert.deepEqual(cols.map((c) => [c.round, c.status, c.series.length]), [[1, "current", 8], [2, "future", 4], [3, "future", 2], [4, "future", 1]]);
  assert.deepEqual([cols[0].series[0].a, cols[0].series[0].b], [0, 15]);
  const r1 = { round: 1, series: Array.from({ length: 8 }, (_, k) => ({ a: bracket[2 * k], b: bracket[2 * k + 1], winner: bracket[2 * k], user: k === 0, wins: [4, 2], games: [] })) };
  cols = bracketColumns({ round: 2, bracket: r1.series.map((s) => s.winner), rounds: [r1], out: false });
  assert.deepEqual(cols.map((c) => c.status), ["done", "current", "future", "future"]);
  assert.equal(cols[1].series.length, 4);
  const fin = bracketColumns({ round: 5, bracket: [0], rounds: [1, 2, 3, 4].map((n) => ({ round: n, series: Array.from({ length: 2 ** (4 - n) }, () => ({ a: 0, b: 1, winner: 0 })) })), out: false });
  assert.deepEqual(fin.map((c) => c.status), ["done", "done", "done", "done"]);
  assert.deepEqual(bracketColumns(null), []);
});

test("user series reads the last series regardless of bracket side", () => {
  const po = { rounds: [{ round: 1, series: [{ a: 8, b: 0, winner: 0, user: true, wins: [2, 4], games: [{ won: true }] }, { a: 1, b: 2, user: false, winner: 1 }] }] };
  const s = userSeries(po);
  assert.equal(s.opp, 8); assert.equal(s.won, true); assert.deepEqual(s.wins, [4, 2]);
  assert.equal(userSeries({ rounds: [] }), null);
});

const view3 = { phase: "draft", draft: { candidates: ["a", "b", "c"].map((id) => ({ card: { id }, hint: {} })) } };
test("draft: flip toggles one card at a time, pick sends the move only for a candidate in the draft phase", () => {
  let s = initialDraft();
  s = draftReducer(s, { type: "flip", id: "a" }, view3).state; assert.equal(s.flipped, "a");
  s = draftReducer(s, { type: "flip", id: "b" }, view3).state; assert.equal(s.flipped, "b");
  s = draftReducer(s, { type: "flip", id: "b" }, view3).state; assert.equal(s.flipped, null);
  assert.equal(draftReducer(s, { type: "flip", id: "zzz" }, view3).state.flipped, null);
  assert.deepEqual(draftReducer(s, { type: "pick", id: "c" }, view3).move, { type: "draft_pick", id: "c" });
  assert.equal(draftReducer(s, { type: "pick", id: "zzz" }, view3).move, null);
  assert.equal(draftReducer(s, { type: "pick", id: "c" }, { ...view3, phase: "roster" }).move, null);
});

const cards = Array.from({ length: 9 }, (_, i) => ({ id: `c${i}`, salary: 10 }));
test("roster board: tap-select swaps positions, release removes from kept, extras beyond 8 are flagged by the check", () => {
  let b = initialBoard({ roster: cards });
  assert.equal(keptOf(b).length, 9);
  b = boardReducer(b, { type: "tap", id: "c0" }); assert.equal(b.sel, "c0");
  b = boardReducer(b, { type: "tap", id: "c7" }); assert.equal(b.sel, null); assert.equal(b.order[0], "c7"); assert.equal(b.order[7], "c0");
  b = boardReducer(b, { type: "tap", id: "c1" }); b = boardReducer(b, { type: "tap", id: "c1" }); assert.equal(b.sel, null);          // aynı karta tekrar = seçim kalkar
  assert.deepEqual(boardCheck(b, cards, 100).problems, ["too_many"]);
  b = boardReducer(b, { type: "tap", id: "c8" }); b = boardReducer(b, { type: "release" });
  assert.deepEqual(b.released, ["c8"]); assert.equal(keptOf(b).length, 8);
  const ok = boardCheck(b, cards, 100); assert.equal(ok.ok, true); assert.equal(ok.spent, 80); assert.equal(ok.left, 20); assert.equal(ok.pct, 80);
  assert.deepEqual(boardCheck(b, cards, 70).problems, ["over_cap"]);
  b = boardReducer(b, { type: "swap", a: "c2", b: "c3" }); assert.equal(b.order.indexOf("c2") > b.order.indexOf("c3"), true);
  const before = b.order.slice(); b = boardReducer(b, { type: "swap", a: "c8", b: "c3" }); assert.deepEqual(b.order, before);                // bırakılmış kart yer değiştirmez
  b = boardReducer(b, { type: "release", id: "c8" }); assert.deepEqual(b.released, []);                                                     // geri al
  let few = initialBoard({ roster: cards.slice(0, 6) });
  for (const id of ["c0", "c1", "c2"]) few = boardReducer(few, { type: "release", id });
  assert.deepEqual(boardCheck(few, cards, 100).problems, ["too_few"]);
});

test("saved run parsing and aging rows", () => {
  assert.deepEqual(parseSavedRun('{"run_id":"abc","token":"t"}'), { run_id: "abc", token: "t" });
  assert.equal(parseSavedRun("{oops"), null); assert.equal(parseSavedRun('{"run_id":1}'), null); assert.equal(parseSavedRun(null), null);
  const r = agingRow({ before: { id: "x", name: "A", off: 70, dfn: 60, chem: 50, salary: 10 }, after: { off: 73, dfn: 61, chem: 51, salary: 12 }, how: "curve" });
  assert.equal(r.label, "Projected"); assert.deepEqual(r.delta, { off: 3, dfn: 1, chem: 1, salary: 2 });
  const ret = agingRow({ before: { name: "B" }, after: null, how: "retired" }); assert.equal(ret.label, "Retired"); assert.equal(ret.delta, null);
  assert.equal(agingRow({ before: { name: "C" }, after: {}, how: "real" }).label, "Real next season");
});

test("a freshly drafted card lands on the bench; the release tray stays empty until the user releases someone", () => {
  const nine = Array.from({ length: 9 }, (_, i) => ({ id: `c${i}`, salary: 5 }));      // c8 = yeni draft edilen
  let b = initialBoard({ roster: nine });
  let l = boardLayout(b);
  assert.deepEqual(l.starters, ["c0", "c1", "c2", "c3", "c4"]); assert.deepEqual(l.bench, ["c5", "c6", "c7", "c8"]); assert.deepEqual(l.tray, []);
  assert.deepEqual(boardCheck(b, nine, 100).problems, ["too_many"]);                                                                   // "need to cut 1" uyarısı aynen
  b = boardReducer(b, { type: "release", id: "c6" }); l = boardLayout(b);
  assert.deepEqual(l.tray, ["c6"]); assert.deepEqual(l.bench, ["c5", "c7", "c8"]); assert.equal(boardCheck(b, nine, 100).ok, true);
});

test("R2 helpers: joker effect text, sign plan/check, decision buttons, trade targets", async () => {
  const m = await import("../src/game/franchise/franchiseModel.js");
  assert.deepEqual(m.jokerEffect({ kind: "pair", id: "pair-a-b", b: 0.0325 }), { key: "fr_jk_eff_pair", p: { a: 3.3 } });
  assert.equal(m.jokerEffect({ kind: "mod", id: "five-out", b: 0.04 }).p.h, 2); assert.equal(m.jokerEffect({ kind: "opp", id: "grit-grind", b: 0.04 }).key, "fr_jk_eff_grit");
  assert.equal(m.jokerEffect({ kind: "mod", id: "heliocentric-bargain", b: 0.04 }).p.a, 8); assert.equal(m.jokerEffect({ kind: "mod", id: "twin-towers", b: 0.03 }).key, "fr_jk_eff_twin");
  const roster = Array.from({ length: 9 }, (_, i) => ({ id: `c${i}`, name: `P${i}`, salary: 8 }));
  const view = { roster, roster_size: 8, cap: 80 };
  assert.equal(m.signPlan(view, { salary: 5 }).need, 2);
  assert.deepEqual(m.signCheck(view, { salary: 5 }, ["c0"]), { ok: false, reason: "release" });
  assert.equal(m.signCheck(view, { salary: 5 }, ["c0", "c1"]).ok, true);
  assert.equal(m.signCheck(view, { salary: 40 }, ["c0", "c1"]).reason, "over_cap");
  assert.deepEqual(m.decisionButtons({ kind: "injury" }).map((b) => b.choice), ["rest", "play_through"]);
  assert.deepEqual(m.decisionButtons({ kind: "chem", cards: [{ id: "a" }, { id: "b" }] }).map((b) => `${b.choice}${b.id || ""}`), ["benchа".replace("а", "a"), "benchb", "ride"]);
  assert.deepEqual(m.decisionButtons({ kind: "deadline" }).map((b) => b.choice), ["accept", "decline"]); assert.deepEqual(m.decisionButtons(null), []);
  assert.equal(m.mustDecide({ pending_decision: { kind: "injury" } }), true); assert.equal(m.mustDecide({}), false);
  assert.deepEqual(m.tradeTargets({ standings: [{ team: 3, name: "C", short: "C", rating: 5 }, { team: 0, you: true }, { team: 1, name: "A", short: "A", rating: 9 }] }).map((x) => x.team), [1, 3]);
  assert.equal(m.rosterKey({ roster: [{ id: "x" }, { id: "y" }] }), "x|y");
  assert.deepEqual(m.jokerWho({ who: ["c1", "zz"] }, roster), ["P1"]);
});

test("R3 helpers: 10-season map, mode states, coach effect, new-run body, awards rows", async () => {
  const m = await import("../src/game/franchise/franchiseModel.js");
  assert.equal(m.seasonMap({ seasons: 10, season: 3, phase: "regular", history: [] }).length, 10);
  const meta = { points: 4, unlocks: ["coach"], catalog: { "era-80s": 4, capped: 6, coach: 3 } };
  const by = (id) => m.RUN_MODES.find((x) => x.id === id);
  assert.deepEqual(m.modeState(by("campaign"), null), { locked: false, reason: null, cost: 0, affordable: true });
  assert.equal(m.modeState(by("era-80s"), null).reason, "signin");
  assert.deepEqual(m.modeState(by("era-80s"), meta), { locked: true, reason: "points", cost: 4, affordable: true });
  assert.equal(m.modeState(by("capped"), meta).affordable, false);
  assert.equal(m.modeState(by("era-80s"), { ...meta, unlocks: ["era-80s"] }).locked, false);
  assert.equal(m.RUN_MODES.length, 7); assert.equal(by("daily").seasons, 5);
  assert.deepEqual(m.coachEffect({ tag: "OFF GURU" }), { key: "fr_fo_coach_off", p: { a: 3 } });
  assert.equal(m.coachEffect({ tag: "DEF GURU" }).key, "fr_fo_coach_def"); assert.equal(m.coachEffect({ tag: null }).key, "fr_fo_coach_neutral");
  assert.deepEqual(m.newRunBody("campaign", { coach: "steve-kerr", scout4: true }, meta), { mode: "campaign", coach: "steve-kerr" });   // scout4 kilitli → gönderilmez
  assert.deepEqual(m.newRunBody("capped", { coach: "x", scout4: true }, null), { mode: "capped" });
  assert.equal(m.awardRows(null), null);
  assert.deepEqual(m.awardRows({ mvp: { id: "a" }, mvp_you: true, all_league: [1, 2], all_league_you: 2, streak: 2 }), { mvp: { id: "a" }, mvpYou: true, allLeague: [1, 2], alYou: 2, streak: 2, dynasty: true });
});

test("R4 race helpers: url + search parsing", async () => {
  const m = await import("../src/game/franchise/franchiseModel.js");
  assert.equal(m.raceUrl("ab-_9", "https://x.test"), "https://x.test/basketball/game/franchise?race=ab-_9");
  assert.equal(m.raceFromSearch("?race=abc123&x=1"), "abc123"); assert.equal(m.raceFromSearch(""), ""); assert.equal(m.raceFromSearch("?a=1"), "");
});

test("R4 league helpers: countdown + status + snake label", async () => {
  const m = await import("../src/game/franchise/leagueModel.js");
  assert.equal(m.secsLeft(45000, 0), 45); assert.equal(m.secsLeft(45000, 1200), 44); assert.equal(m.secsLeft(500, 9000), 0); assert.equal(m.secsLeft(null, 0), null);
  const v = { phase: "draft", room: { you: 1, on_clock: 1 }, league: { humans: [{ team: 0, ready: false }, { team: 1, ready: true }] } };
  assert.deepEqual(m.leagueStatus(v), { phase: "draft", draftClock: 1, yourTurn: true, iAmReady: false, pendingDecision: false, inSeries: false });
  const r = { phase: "roster", room: { you: 1 }, league: { humans: [{ team: 1, ready: true }] }, pending_decision: {}, playoffs: { user_in: true, out: false } };
  assert.equal(m.leagueStatus(r).iAmReady, true); assert.equal(m.leagueStatus(r).pendingDecision, true); assert.equal(m.leagueStatus(r).inSeries, true);
  assert.equal(m.snakeLabel([0, 1, 2, 2, 1, 0]), "1·2·3·3·2·1");
});
