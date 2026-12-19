/* Spin & Build — Faz 1 giriş ekranları (docs/GAME_UI_REBUILD_PLAN.md).
   Mockup: In Site 3a/3b/3g/4g. Metin final. (Futbol girişi 2026-12'de kaldırıldı.) */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { ERA_UI } from "../src/game/ui/eraUi.js";
import { COURT_SLOTS, COURT_LINES, slotLabel } from "../src/game/ui/boardGeometry.js";

const here = dirname(fileURLToPath(import.meta.url));
const src = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

test("mod seçimi: dört kart, mockup metni", () => {
  const m = src("i18n", "games.en.js");   // Faz 5c: mockup metni sözlükte (EN)
  for (const t of ["Spin & Build", "Same Screen", "With a Friend", "Online Opponent",
    "Build solo and chase the leaderboard.", "Two players, one device, take turns.",
    "Share a 6-character code. Build privately, then face off.", "Jump into an open room and get matched.",
    "Spin a team and season. Pick one player. Fill your lineup."]) assert.ok(m.includes(t), t);
  assert.match(src("pages", "GameModeSelect.jsx"), /<ModeSelect sport="basketball"/);
});

test("eski ModeGrid ve ProcessSteps kaldırıldı, eski mod/idle/step CSS'i silindi", () => {
  assert.equal(existsSync(join(here, "..", "src", "game", "ModeGrid.jsx")), false);
  assert.equal(existsSync(join(here, "..", "src", "game", "ProcessSteps.jsx")), false);
  const css = src("game", "game.css");
  assert.doesNotMatch(css, /\.g-modes?\b|\.g-mode-|\.g-fb-idle|\.g-step-|\.g-pstep|\.g-lb-head/);
});

test("dönem kartları: 6 dönem, mockup renkleri ve ▲/▼ etiketleri", () => {
  assert.deepEqual(Object.keys(ERA_UI), ["magic_bird", "jordan", "dead_ball", "proto", "small_ball", "parity"]);
  assert.equal(ERA_UI.small_ball.color, "#4cd98c");
  assert.equal(ERA_UI.magic_bird.up, "Ecosystems, Bigs");
  assert.equal(ERA_UI.parity.dn, "One-dimensional roles");
});

test("hub: mockup adımları, kural setleri ve kort önizlemesi", () => {
  const g = src("pages", "LineupGame.jsx") + src("i18n", "games.en.js");
  for (const t of ["Pick era", "Spin & draft 9", "Hire coach", "Simulate 82",
    "Distance & style fit", "5 starters + 4 bench", "Offense & defense grades", "Playoffs & awards glory"])
    assert.ok(g.includes(t), t);
  assert.match(g, /<SetupHub sport="basketball"/);
  assert.match(g, /<EraStep eras=\{ERAS\}/);
  assert.equal(COURT_SLOTS.length, 5);
  assert.equal(COURT_LINES[0], "M1 1H99V69H1Z");
  assert.equal(slotLabel({ id: "B1", pos: "PG" }), "PG");
});

test("liderlik: LeaderboardCard, skor 100 üzerinden Lineup Fit", () => {
  assert.match(src("game", "LeaderboardPanel.jsx"), /<LeaderboardCard/);
  assert.match(src("i18n", "games.en.js"), /LINEUP FIT SCORE OUT OF 100/);
});
