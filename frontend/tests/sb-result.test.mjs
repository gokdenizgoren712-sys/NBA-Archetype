/* Spin & Build — Faz 3: koç/menajer, sonuç sayfaları (docs/GAME_UI_REBUILD_PLAN.md). Mockup 3d/4d/3e/11c. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

test("koç: tek bileşen; CTA 'Hire <ad>' (futbol menajeri 2026-12'de kaldırıldı)", () => {
  const c = src("game", "CoachPicker.jsx");
  assert.match(c, /sport = "basketball"/);
  assert.doesNotMatch(c, /football|Attack|Defence/);
  assert.match(c, /\[t\("gm\.cp\.offense"\), o\.off\], \[t\("gm\.cp\.defense"\), o\.def\]/);
  assert.match(src("i18n", "games.en.js"), /"gm\.cp\.hire": "Hire \{name\}"/);
  assert.match(src("pages", "LineupGame.jsx"), /<CoachPicker sport="basketball"/);
});

test("basketbol sonuç: Lineup Fit + Five Pillars | rotasyon; sezon motoru ScoreReveal'da", () => {
  const r = src("game", "ui", "ResultStage.jsx");
  assert.match(src("i18n", "games.en.js"), /"gm\.res\.eyebrow": "LINEUP FIT"/);
  assert.match(r, /PillarBars/);
  assert.match(src("i18n", "games.en.js"), /240 \/ 240 MIN/);
  assert.match(src("i18n", "games.en.js"), /▶ Simulate season/);
  const g = src("pages", "LineupGame.jsx");
  assert.match(g, /const sim = useSeasonSim\(/);
  assert.match(g, /<ResultStage /);
  assert.match(g, /<SeasonResult sim=\{sim\}/);
});

test("SeasonSimPanel: görünüm ayrıldı, eski kullanım (kendi motorunu kuran) aynı kaldı", () => {
  const s = src("game", "SeasonSimPanel.jsx");
  assert.match(s, /export function SeasonSimView/);
  assert.match(s, /export default function SeasonSimPanel\(props\)/);
  assert.match(s, /hideIdle && stage === "idle"/);
});

test("futbol kaldırıldı: sayfa ve oyun klasörleri yok", () => {
  assert.equal(existsSync(join(here, "..", "src", "pages", "football")), false);
  assert.equal(existsSync(join(here, "..", "src", "game", "football")), false);
  assert.doesNotMatch(src("game", "game.css"), /fb-play|g-fb-wheels|g-tie-score/);
});

test("eski koç/sonuç CSS'i silindi", () => {
  const css = src("game", "game.css");
  assert.doesNotMatch(css, /\.g-coach|\.g-result-hero|\.g-result-grade|\.g-sq-cols|\.g-score-pct/);
});

test("Faz 3 dosyaları mevcut", () => {
  for (const f of ["result.css", "result-basketball.css", "PillarBars.jsx", "ResultStage.jsx"])
    assert.equal(existsSync(join(here, "..", "src", "game", "ui", f)), true, f);
});
