import { test } from "node:test";
import assert from "node:assert/strict";
import {
  toCardProps, salaryBar, canAdd, deckProblems, classMix, filterCards, parseSavedDeck, logLine, nameMap, fatigueLabel,
  selectReducer, initialSelect, canSubmit, fatigueFor, pairsFor, labelPlacements, deckMessage, moveMessage, onlineBanner, openAttackers, openDefenders, isLocked, stageOf, resultOf, lastQuarter,
} from "../src/game/duel/duelModel.js";

const card = (i, o = {}) => ({ id: `${i}:2025-26`, player_id: i, name: `P${i}`, season: "2025-26", team: "XXX", position: "PG", primary_arch: "Hub",
  class_group: "carrier", rarity: "starter", off: 80, dfn: 70, chem: 60, salary: 10, badges: [], ...o });

test("card props: no team abbreviation, game stats + rarity, no rating", () => {
  const { player, game } = toCardProps(card(1, { rarity: "legend", badges: [{ name: "Gravity", power: 90 }] }));
  assert.equal(player.PLAYER_NAME, "P1"); assert.equal(player.TEAM_ABBREVIATION, undefined); assert.equal(player.overall_score, undefined);
  assert.deepEqual([game.off, game.dfn, game.chem, game.rarity, game.salary], [80, 70, 60, "legend", 10]);
});

test("salary bar reads the cap from the server value and flags overspend", () => {
  const cs = [card(1, { salary: 30 }), card(2, { salary: 25 })];
  assert.deepEqual(salaryBar(cs, 110), { spent: 55, cap: 110, left: 55, pct: 50, over: false });
  assert.equal(salaryBar(cs, 50).over, true); assert.equal(salaryBar([], 0).pct, 0);
});

test("canAdd: full, duplicate, same player, over cap with reserve for the empty slots", () => {
  const deck = [card(1, { salary: 30 })];
  assert.equal(canAdd(deck, card(2, { salary: 10 }), 110, 4), null);
  assert.equal(canAdd(deck, card(1, {}), 110, 4), "dup");
  assert.equal(canAdd(deck, card(9, { id: "9:2024-25", player_id: 1 }), 110, 4), "same_player");
  assert.equal(canAdd(deck, card(3, { salary: 41 }), 110, 4), "over_cap"); // 30+41+10*4 = 111 > 110
  assert.equal(canAdd(Array.from({ length: 12 }, (_, i) => card(i)), card(99), 999), "full");
});

test("deck problems and class mix", () => {
  const ok = Array.from({ length: 12 }, (_, i) => card(i, { class_group: ["carrier", "finisher", "defense", "system"][i % 4] }));
  assert.deepEqual(deckProblems(ok, 200), []);
  assert.deepEqual(classMix(ok), { carrier: 3, finisher: 3, defense: 3, system: 3 });
  assert.deepEqual(deckProblems(ok.slice(0, 5), 200), ["size"]);
  assert.ok(deckProblems(ok, 50).includes("over_cap"));
});

test("filter: group, rarity, accent-insensitive search", () => {
  const cs = [card(1, { name: "Nikola Jokić", class_group: "system" }), card(2, { name: "Luka Dončić", rarity: "star" }), card(3)];
  assert.equal(filterCards(cs, { q: "jokic" }).length, 1);
  assert.equal(filterCards(cs, { q: "doncic", rarity: "star" }).length, 1);
  assert.equal(filterCards(cs, { group: "system" })[0].id, "1:2025-26");
  assert.equal(filterCards(cs, {}).length, 3);
});

test("saved deck parsing survives corrupt storage", () => {
  assert.equal(parseSavedDeck("{oops"), null); assert.equal(parseSavedDeck(null), null);
  assert.deepEqual(parseSavedDeck(JSON.stringify({ ids: ["a:1"], level: "nope" })), { ids: ["a:1"], level: "medium", season: null });
  assert.equal(parseSavedDeck(JSON.stringify({ ids: [1, 2] })), null);
});

test("log lines use card names; misses and unassisted shots", () => {
  const n = { a: "Hub Guy", b: "Spacer Guy", c: "Stopper" };
  assert.equal(logLine({ side: 0, shooter: "b", passer: "a", pts: 3, three: true, defender: "c" }, n), "Hub Guy → Spacer Guy, three, +3");
  assert.equal(logLine({ side: 1, shooter: "b", passer: null, pts: 2, three: false, defender: "c" }, n), "↘ Spacer Guy, jumper, +2");
  assert.match(logLine({ side: 0, shooter: "b", pts: 0, three: true, defender: "c" }, n), /Spacer Guy misses a three \(Stopper defends\)/);
  assert.deepEqual(nameMap({ deck: [{ id: "x", name: "X" }], opp_revealed: [{ id: "y", name: "Y" }] }), { x: "X", y: "Y" });
  assert.equal(fatigueLabel(0.9), "-10%"); assert.equal(fatigueLabel(1), null);
});

const lineupView = (o = {}) => ({ phase: "lineup", you: 0, available: ["a", "b", "c", "d", "e", "f"], submitted: false, ...o });

test("lineup selection: toggle up to 5 available cards, tactic, then submit", () => {
  let s = initialSelect();
  const step = (a, v = lineupView()) => { const r = selectReducer(s, a, v); s = r.state; return r.move; };
  for (const id of ["a", "b", "c", "d", "e"]) step({ type: "toggle", id });
  step({ type: "toggle", id: "f" });           // 6th ignored
  assert.deepEqual(s.picked, ["a", "b", "c", "d", "e"]);
  assert.equal(step({ type: "submit" }), null); // no tactic yet
  step({ type: "tactic", tactic: "bogus" }); assert.equal(s.tactic, null);
  step({ type: "tactic", tactic: "zone" });
  assert.deepEqual(step({ type: "submit" }), { type: "lineup", lineup: ["a", "b", "c", "d", "e"], tactic: "zone" });
  step({ type: "toggle", id: "a" }); assert.equal(s.picked.length, 4);
  step({ type: "toggle", id: "zzz" }); assert.equal(s.picked.length, 4);              // unavailable (benched) card
  assert.equal(canSubmit(s, lineupView({ submitted: true })), false);
  assert.deepEqual(selectReducer(s, { type: "toggle", id: "a" }, lineupView({ submitted: true })).state, s);
});

const mView = (o = {}) => ({ phase: "matchup", you: 0, lineup: ["d1", "d2", "d3"], opp_lineup: ["a1", "a2", "a3"],
  matchup: { your_turn: true, pairs: [{ a1: "d1" }, {}], locked: [[0, "a1"]] }, ...o });

test("matchup tap-select: own defender then target; drop makes the same move; locks and used cards are respected", () => {
  const v = mView();
  assert.deepEqual(openAttackers(v), ["a2", "a3"]); assert.deepEqual(openDefenders(v), ["d2", "d3"]);
  assert.equal(isLocked(v, "a1"), true); assert.equal(isLocked(v, "a2"), false);
  let r = selectReducer(initialSelect(), { type: "pickDefender", id: "d1" }, v);   // already used → ignored
  assert.equal(r.state.sel, null);
  r = selectReducer(r.state, { type: "pickDefender", id: "d2" }, v); assert.equal(r.state.sel, "d2");
  assert.equal(selectReducer(r.state, { type: "pickAttacker", id: "a1" }, v).move, null);   // a1 locked/assigned
  const done = selectReducer(r.state, { type: "pickAttacker", id: "a3" }, v);
  assert.deepEqual(done.move, { type: "assign", defender: "d2", attacker: "a3" }); assert.equal(done.state.sel, null);
  assert.deepEqual(selectReducer(initialSelect(), { type: "drop", defender: "d3", attacker: "a2" }, v).move, { type: "assign", defender: "d3", attacker: "a2" });
  assert.equal(selectReducer(initialSelect(), { type: "drop", defender: "d3", attacker: "a1" }, v).move, null);
  const theirs = mView({ matchup: { your_turn: false, pairs: [{}, {}], locked: [] } });
  assert.equal(selectReducer(initialSelect(), { type: "pickDefender", id: "d2" }, theirs).state.sel, null);
});

test("stage and result", () => {
  assert.equal(stageOf(lineupView()), "lineup"); assert.equal(stageOf(lineupView({ submitted: true })), "waiting");
  assert.equal(stageOf(mView()), "matchup"); assert.equal(stageOf({ phase: "done" }), "done"); assert.equal(stageOf(null), "none");
  assert.deepEqual(resultOf({ phase: "done", you: 0, winner: 0, score: [100, 90], seed: "abc" }), { won: true, diff: 10, you: 100, opp: 90, seed: "abc" });
  assert.equal(resultOf({ phase: "lineup" }), null);
  assert.equal(lastQuarter({ quarters: [{ q: 1 }, { q: 2 }] }).q, 2); assert.equal(lastQuarter({}), null);
});

test("fatigue: lineup phase warns about next quarter, later phases use the live multiplier; pairs from preview vs view", () => {
  const v = { phase: "lineup", fatigue: { a: 0.9 }, fatigue_now: { a: 1 }, pair_fit: [{ a: "a", b: "b", affinity: 0.8 }] };
  assert.equal(fatigueFor(v, "a"), 0.9); assert.equal(fatigueFor({ ...v, phase: "matchup" }, "a"), 1);
  assert.equal(fatigueFor({ ...v, phase: "matchup", fatigue_now: { a: 0.9 } }, "a"), 0.9);
  assert.deepEqual(pairsFor(v, { pair_fit: [{ a: "x", b: "y", affinity: 0.7 }] }), [{ a: "x", b: "y", affinity: 0.7 }]);
  assert.deepEqual(pairsFor({ ...v, phase: "matchup" }, null), v.pair_fit);
  assert.equal(pairsFor(v, null).length, 0);
  assert.equal(pairsFor({ phase: "matchup", pair_fit: [1, 2, 3, 4, 5].map((i) => ({ a: `${i}`, b: "z", affinity: 0.5 })) }).length, 3);
});

test("pair labels never overlap, even when all pairs share the same midpoint", () => {
  const pos = { a: { x: 100, y: 50 }, b: { x: 500, y: 50 }, c: { x: 200, y: 50 }, d: { x: 400, y: 50 }, e: { x: 250, y: 50 }, f: { x: 350, y: 50 } };
  const pairs = [{ a: "a", b: "b", affinity: 0.8 }, { a: "c", b: "d", affinity: 0.8 }, { a: "e", b: "f", affinity: 0.8 }];   // hepsinin orta noktası x=300
  const out = labelPlacements(pairs, pos);
  assert.equal(out.length, 3);
  for (let i = 0; i < out.length; i++) for (let j = i + 1; j < out.length; j++) {
    const dx = Math.abs(out[i].x - out[j].x), dy = Math.abs(out[i].y - out[j].y);
    assert.ok(dx >= 56 || dy >= 15, `labels ${i}/${j} overlap (${dx.toFixed(0)}, ${dy.toFixed(0)})`);
  }
  assert.deepEqual(labelPlacements([{ a: "a", b: "zzz", affinity: 0.5 }], pos), []);           // ölçülmemiş kart atlanır
});

test("room messages and online banner", () => {
  assert.deepEqual(deckMessage(["a:1", "b:1"]), { t: "action", v: { type: "deck", cards: ["a:1", "b:1"] } });
  assert.deepEqual(moveMessage({ type: "assign", defender: "x", attacker: "y" }), { t: "action", v: { type: "assign", defender: "x", attacker: "y" } });
  const v = { phase: "lineup", room: { my_deadline: true, opp_ai: true, you_ai: false, opponent: { name: "Deniz", connected: false } } };
  assert.deepEqual(onlineBanner(v, 12400), { secs: 13, mine: true, oppAi: true, youAi: false, oppName: "Deniz", oppOnline: false });
  assert.equal(onlineBanner({ phase: "done", room: {} }, 5000).secs, null); assert.equal(onlineBanner({ phase: "lineup" }, null).secs, null);
});

test("ranked + cup helpers", async () => {
  const m = await import("../src/game/duel/duelModel.js");
  assert.deepEqual(m.ratingChange({ room: { rating: { before: 1000, after: 1024, delta: 24 } } }), { label: "+24", after: 1024, up: true, down: false });
  assert.equal(m.ratingChange({ room: { rating: { before: 1000, after: 984, delta: -16 } } }).label, "\u221216");
  assert.equal(m.ratingChange({ room: { rating: null } }), null); assert.equal(m.ratingChange(null), null);
  assert.equal(m.waitLabel(65), "1:05"); assert.equal(m.waitLabel(-3), "0:00"); assert.equal(m.windowLabel(100), "\u00b1100"); assert.equal(m.windowLabel(null), "any");
  assert.deepEqual(m.oppFor({ room: { opponent: { name: "Deniz", team: { name: "Metro Hawks", colors: ["#111", "#eee"], short: "MET" } } } }).name, "Deniz");
  assert.equal(m.oppFor({ room: { opponent: { name: "Deniz", team: { colors: ["#1", "#2"] } } } }).colors[0], "#1"); assert.equal(m.oppFor({}).name, "");
  assert.equal(m.cupStageKey("F"), "duel_cup_final"); assert.equal(m.cupStageKey("SF2"), "duel_cup_semi");
  const v = { role: "spectator", cup: { bracket: [{ id: "SF1", done: true }, { id: "SF2", live: true }, { id: "F" }], champion_pid: null, seed_you: 1, players: 3 } };
  assert.deepEqual(m.cupSummary(v), { done: 1, total: 3, live: ["SF2"], champion: null, seedYou: 1, players: 3, spectator: true });
  assert.equal(m.cupSummary({}), null);
});

test("daily + history helpers", async () => {
  const m = await import("../src/game/duel/duelModel.js");
  assert.equal(m.rungState(0, 0), "current"); assert.equal(m.rungState(0, 3), "done"); assert.equal(m.rungState(4, 3), "locked"); assert.equal(m.rungState(9, 9, true), "done");
  assert.deepEqual(m.parseGuestLadder('{"seed":"abc123xy","unlocked":4}'), { seed: "abc123xy", unlocked: 4 });
  assert.equal(m.parseGuestLadder('{"seed":"BAD!","unlocked":4}'), null); assert.equal(m.parseGuestLadder('{"seed":"abc123xy","unlocked":11}'), null); assert.equal(m.parseGuestLadder("nope"), null); assert.equal(m.parseGuestLadder(null), null);
  assert.equal(m.marginLabel(12), "+12"); assert.equal(m.marginLabel(-5), "\u22125"); assert.equal(m.marginLabel(0), "\u00b10");
});
