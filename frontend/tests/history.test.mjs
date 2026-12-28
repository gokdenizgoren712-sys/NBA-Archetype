// History bölümü: saf yardımcılar (lib/history.js) + rota/sözlük bağları.
import test from "node:test";
import assert from "node:assert/strict";
import { mergePairs, gridBounds, heat, cellAt, lineScale, polyline, bucketMargins, splitLine } from "../src/lib/history.js";
import { contentLang } from "../src/i18n/coverage.js";
import { DICTS } from "../src/i18n/index.js";

test("mergePairs: (kazanan,kaybeden) anahtarında birleştirir, sonraki liste üstüne yazar", () => {
  const m = mergePairs([{ winner: 100, loser: 90, count: 5 }], [{ winner: 100, loser: 90, count: 1 }, { winner: 101, loser: 99, count: 1 }]);
  assert.equal(m.length, 2);
  assert.equal(m.find((p) => p.winner === 100).count, 1);
});

test("gridBounds / cellAt: üst-sol = en yüksek kazanan, en düşük kaybeden", () => {
  const b = gridBounds([{ winner: 120, loser: 100 }, { winner: 110, loser: 90 }]);
  assert.deepEqual([b.minL, b.maxL, b.minW, b.maxW, b.cols, b.rows], [90, 100, 110, 120, 11, 11]);
  assert.deepEqual(cellAt(b, 0, 0, 110, 110), { loser: 90, winner: 120 });
  assert.deepEqual(cellAt(b, 109, 109, 110, 110), { loser: 100, winner: 110 });
  assert.equal(cellAt(b, -1, 5, 110, 110), null);
  assert.equal(gridBounds([]), null);
});

test("heat: 0 → 0, tek sefer → 0.25, en çok → 1", () => {
  assert.equal(heat(0, 10), 0);
  assert.equal(heat(1, 10), 0.25);
  assert.equal(heat(10, 10), 1);
  assert.ok(heat(5, 10) > 0.25 && heat(5, 10) < 1);
});

test("lineScale/polyline: aralık 50'ye yuvarlanır, y ters çevrilir", () => {
  const sc = lineScale([1500, 1620], 640, 240);
  assert.equal(sc.lo, 1450); assert.equal(sc.hi, 1650);
  assert.ok(sc.y(1620) < sc.y(1500));
  assert.match(polyline([1500, 1620], sc), /^M[\d.]+ [\d.]+ L[\d.]+ [\d.]+$/);
});

test("bucketMargins: cap üstü tek kovaya toplanır", () => {
  const b = bucketMargins([{ margin: 1, games: 5 }, { margin: 40, games: 2 }, { margin: 41, games: 3 }, { margin: 60, games: 4 }], 40);
  assert.deepEqual(b.map((x) => x.games), [5, 2, 7]);
  assert.equal(b.at(-1).tail, true);
});

test("splitLine: 41-7-3", () => assert.deepEqual(splitLine("41-7-3"), ["41", "7", "3"]));

test("History rotaları çevrildi; menü etiketleri iki dilde", () => {
  for (const p of ["/basketball/history", "/basketball/history/elo", "/basketball/history/scorigami", "/basketball/history/margins", "/basketball/history/one-of-one", "/basketball/history/worth-watching", "/basketball/history/craziest", "/basketball/history/heartbreak", "/basketball/history/biggest-shots", "/basketball/history/closers", "/basketball/history/champions", "/basketball/lab", "/basketball/lab/lineups", "/basketball/lab/duos-trios", "/basketball/lab/on-off", "/basketball/lab/closing-lineups", "/basketball/lab/archetype-fit", "/basketball/history/rivalries", "/basketball/history/milestones", "/basketball/history/revenge", "/basketball/lab/assist-network", "/basketball/lab/signature-moves", "/basketball/lab/shot-map", "/basketball/lab/nemesis", "/basketball/history/holidays", "/basketball/history/time-machine", "/basketball/lab/free-throws", "/basketball/lab/shot-quality", "/basketball/lab/rapm"]) assert.equal(contentLang(p, "tr"), "tr");
  for (const k of ["nav.history", "nav.one_of_one", "ex.t.history", "ex.t.margins"]) assert.ok(DICTS.en[k] && DICTS.tr[k], k);
});

// ── F2/F3 yardımcıları ──
import { clockLabel, periodLabel, wpPts, signed, splitNames, archKey, coverageShare, HistoryError } from "../src/lib/history.js";

test("clockLabel / periodLabel", () => {
  assert.equal(clockLabel(222.4), "3:42");
  assert.equal(clockLabel(7), "0:07");
  assert.equal(clockLabel(-1), "—");
  assert.equal(clockLabel(NaN), "—");
  assert.deepEqual([1, 4, 5, 6, 0, "x"].map(periodLabel), ["Q1", "Q4", "OT", "2OT", "—", "—"]);
});

test("wpPts / signed", () => {
  assert.equal(wpPts(0.3812), 38.1);
  assert.equal(wpPts(null), null);
  assert.equal(signed(3.24), "+3.2");
  assert.equal(signed(-1), "\u22121.0");
  assert.equal(signed(0), "0.0");
  assert.equal(signed(undefined), "—");
});

test("splitNames / archKey / coverageShare", () => {
  assert.deepEqual(splitNames("A B | C | D"), ["A B", "C", "D"]);
  assert.deepEqual(splitNames(""), []);
  assert.equal(archKey("Initiator|Rim Runner"), "Initiator + Rim Runner");
  assert.equal(coverageShare({ used: 50, games: 200 }), 0.25);
  assert.equal(coverageShare({ used: 5, games: 0 }), null);
  assert.equal(coverageShare(null), null);
});

test("HistoryError: noData ve noSeason ayrı durumlar", () => {
  assert.equal(new HistoryError(503, "history.no_data", "x").noData, true);
  assert.equal(new HistoryError(404, "history.season_not_found", "x").noSeason, true);
  assert.equal(new HistoryError(404, "history.season_not_found", "x").noData, false);
});

// ── F4 yardımcıları ──
import { hexPoints, diffColor, hexScale, shareColor, COURT_VIEW } from "../src/lib/history.js";

test("hexPoints: 6 köşe, merkeze eşit uzaklıkta", () => {
  const pts = hexPoints(100, 50, 24).split(" ").map((p) => p.split(",").map(Number));
  assert.equal(pts.length, 6);
  for (const [x, y] of pts) assert.ok(Math.abs(Math.hypot(x - 100, y - 50) - 24) < 0.2);
});

test("diffColor / hexScale / shareColor", () => {
  assert.match(diffColor(-0.2), /^rgba\(248,113,113,1\.00\)$/);
  assert.match(diffColor(0.15), /^rgba\(74,222,128,1\.00\)$/);
  assert.match(diffColor(null), /150,150,150/);
  assert.ok(hexScale(1, 100) < hexScale(100, 100));
  assert.equal(hexScale(100, 100), 1);
  assert.equal(hexScale(0, 100), 0.45);
  assert.equal(shareColor(0), "transparent");
  assert.notEqual(shareColor(0.3), "transparent");
});

test("COURT_VIEW pota merkezli kutuyu kapsar", () => {
  assert.ok(COURT_VIEW.x <= -250 && COURT_VIEW.x + COURT_VIEW.w >= 250);
  assert.ok(COURT_VIEW.y <= -420 && COURT_VIEW.y + COURT_VIEW.h >= 60);
});

test("HistoryError.notFound: oyuncu/hamle yok", () => {
  assert.equal(new HistoryError(404, "history.player_not_found", "x").notFound, true);
  assert.equal(new HistoryError(404, "history.move_not_found", "x").notFound, true);
  assert.equal(new HistoryError(404, "history.team_not_found", "x").notFound, false);
});

// ── F5 yardımcıları ──
import { teamSeasonSpec, tripParts, pctDiff } from "../src/lib/history.js";

test("teamSeasonSpec: geçerli takım+sezon", () => {
  assert.equal(teamSeasonSpec("chi ", "1995-96"), "CHI:1995-96");
  assert.equal(teamSeasonSpec("C", "1995-96"), null);
  assert.equal(teamSeasonSpec("CHI", "95-96"), null);
  assert.equal(teamSeasonSpec("", ""), null);
});

test("tripParts / pctDiff", () => {
  assert.deepEqual(tripParts("2of3"), { kind: "seq", n: 2, of: 3 });
  assert.deepEqual(tripParts("technical"), { kind: "technical" });
  assert.deepEqual(tripParts("weird"), { kind: "other" });
  assert.equal(pctDiff(0.85, 0.78), 7);
  assert.equal(pctDiff(null, 0.7), null);
});

import { pickSeasons } from "../src/lib/history.js";
test("pickSeasons: kaynak listesi yeniden eskiye; boş/yoksa null", () => {
  const d = { f2: ["2023-24", "2025-26", "2024-25"], f3: [], f4: undefined };
  assert.deepEqual(pickSeasons(d, "f2"), ["2025-26", "2024-25", "2023-24"]);
  assert.equal(pickSeasons(d, "f3"), null);
  assert.equal(pickSeasons(d, "f4"), null);
  assert.equal(pickSeasons(null, "f2"), null);
});

import { withinNoise } from "../src/lib/history.js";
test("withinNoise: |değer| < 2·SE gürültü sayılır", () => {
  assert.equal(withinNoise(5, 5.6), true);
  assert.equal(withinNoise(-5, 5.6), true);
  assert.equal(withinNoise(17.8, 5.6), false);
  assert.equal(withinNoise(11.2, 5.6), false);
  assert.equal(withinNoise(null, 5), false);
  assert.equal(withinNoise(3, 0), false);
  assert.equal(withinNoise(3, undefined), false);
});

import { xptsColor } from "../src/lib/history.js";
test("xptsColor: az atışlı kutu soluk, yön rengi doğru", () => {
  const alpha = (c) => Number(c.match(/,([\d.]+)\)$/)[1]);
  assert.match(xptsColor(0.4, 20), /^rgba\(74,222,128/);
  assert.match(xptsColor(-0.4, 20), /^rgba\(248,113,113/);
  assert.ok(alpha(xptsColor(1.9, 1)) < alpha(xptsColor(1.9, 20)));
  assert.ok(alpha(xptsColor(0.3, 1)) < alpha(xptsColor(0.3, 20)));
  assert.match(xptsColor(undefined, 5), /150,150,150/);
});

import { evidenceLevel } from "../src/lib/evidence.js";
test("evidenceLevel: alan yoksa/bilinmiyorsa rozet yok", () => {
  assert.equal(evidenceLevel("low"), "low"); assert.equal(evidenceLevel("med"), "med"); assert.equal(evidenceLevel("high"), "high");
  assert.equal(evidenceLevel(undefined), null); assert.equal(evidenceLevel(null), null); assert.equal(evidenceLevel("x"), null); assert.equal(evidenceLevel(""), null);
});

import { gamesNoteArgs } from "../src/lib/history.js";
test("gamesNoteArgs: yalnız used_pct<90 ve alanlar varken not", () => {
  assert.deepEqual(gamesNoteArgs({ schedule_games: 1271, used_pct: 50.1 }), { used: 637, total: 1271 });
  assert.equal(gamesNoteArgs({ schedule_games: 1271, used_pct: 95 }), null);
  assert.equal(gamesNoteArgs({ r2: 0.1 }), null);
  assert.deepEqual(gamesNoteArgs({ schedule_games: 1314, used_games: 534, used_pct: 40.6 }), { used: 534, total: 1314 });
  assert.equal(gamesNoteArgs(undefined), null);
});

import { defenseView } from "../src/lib/evidence.js";
test("defenseView: bayrak kapalı/alan yok → satır yok; kurallar", () => {
  assert.equal(defenseView({}), null);
  assert.equal(defenseView(undefined), null);
  assert.equal(defenseView({ defense_score: null, defense_note: "no_model" }), null);
  assert.equal(defenseView({ defense_score: null, defense_note: null }), null);
  assert.deepEqual(defenseView({ defense_score: 95, defense_score_pos: 99, defense_note: null }), { score: 95, pos: 99, early: false, lowMinutes: false });
  assert.deepEqual(defenseView({ defense_score: 62, defense_score_pos: null, defense_pos_note: "position_not_bref" }), { score: 62, pos: null, early: false, lowMinutes: false });
  assert.equal(defenseView({ defense_score: 40, defense_note: "early_season" }).early, true);
  assert.deepEqual(defenseView({ defense_score: null, defense_note: "low_minutes" }), { score: null, pos: null, early: false, lowMinutes: true });
});

import { archLabel, traitAdj, traitAdj2, traitEst, traitOf, isBeforeTraitData } from "../src/lib/trait.js";
test("trait: alanlı/alansız/est/adj2/eski sezon", () => {
  assert.equal(archLabel({ primary_arch: "Engine", trait_adj: "Gravity" }), "Gravity Engine");
  assert.equal(archLabel({ primary_arch: "Engine" }), "Engine");                 // alan yok → bugünkü görünüm
  assert.equal(archLabel({ primary_arch: "Engine", trait_adj: null }), "Engine");
  assert.equal(archLabel({ primary_arch: "Engine", trait_adj: "  " }), "Engine");
  assert.equal(archLabel({ primary_arch: "Ecosystem", trait_adj: "Pick-and-Roll" }), "Pick-and-Roll Ecosystem");
  assert.equal(archLabel(undefined, "Hub"), "Hub");
  assert.equal(traitEst({ trait_adj: "Gravity", trait_est: true }), true);
  assert.equal(traitEst({ trait_adj: null, trait_est: true }), false);           // sıfat yoksa işaret yok
  assert.equal(traitEst({ trait_adj: "Gravity" }), false);
  assert.equal(traitAdj2({ trait_adj2: "Shotmaker" }), "Shotmaker");
  assert.equal(traitAdj2({}), null);
  assert.equal(traitAdj({}), null);
  assert.deepEqual(traitOf({ trait_adj: "A" }, { trait_adj: "B", trait_est: true }), { trait_adj: "A", trait_adj2: undefined, trait_est: true });
  assert.equal(isBeforeTraitData("2012-13"), true);
  assert.equal(isBeforeTraitData("2013-14"), false);
  assert.equal(isBeforeTraitData("2025-26"), false);
  assert.equal(isBeforeTraitData(undefined), false);
});
