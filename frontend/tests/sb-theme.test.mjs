/* Spin & Build tasarım token'ları (docs/GAME_UI_REBUILD_PLAN.md, Faz 0).
   Değerler mockup'tan (Basketball.dc.html) ve brief'ten birebir. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { SPORT_THEMES, sportTheme, gameClass } from "../src/game/ui/sportTheme.js";

const here = dirname(fileURLToPath(import.meta.url));
const css = readFileSync(join(here, "..", "src", "game", "ui", "sport-theme.css"), "utf8");

test("spor accent'i: basketbol altın — tek değişken seti; futbol teması yok", () => {
  assert.match(css, /\.sb-game\.sport-basketball \{\s*--sb-accent: #FFB11B;/);
  assert.doesNotMatch(css, /sport-football/);
  assert.equal(SPORT_THEMES.basketball.accent, "#FFB11B");
  assert.equal(SPORT_THEMES.football, undefined);
});

test("draft boyutları ve etiketler: 9 (5+4), Team / Year, 82 maç", () => {
  const b = sportTheme("basketball");
  assert.deepEqual([b.draftSize, b.starters, b.bench], [9, 5, 4]);
  assert.equal(b.starters + b.bench, b.draftSize);
  assert.deepEqual([b.teamWord, b.yearWord], ["Team", "Year"]);
  assert.equal(b.simGames, 82);
});

test("bilinmeyen spor basketbola düşer; sarmalayıcı sınıfı doğru", () => {
  assert.equal(sportTheme("hockey").key, "basketball");
  assert.equal(gameClass("football"), "sb-game sport-basketball");
  assert.equal(gameClass("basketball", "x"), "sb-game sport-basketball x");
});

test("mockup paleti: zemin, panel, durum ve mevki renkleri", () => {
  for (const [k, v] of Object.entries({
    "--sb-page": "#0a0a0c", "--sb-side": "#0b0b0d", "--sb-canvas": "#0c0e10",
    "--sb-text": "#f2f2f4", "--sb-opp": "var\\(--opp\\)", "--sb-you": "var\\(--you\\)", "--sb-grade-b": "#5b9dff",
    "--sb-good": "#4ADE80", "--sb-special": "#c58bff",
    "--sb-pos-pg": "#5b9dff", "--sb-pos-sg": "#4fd6c8", "--sb-pos-sf": "#9be564",
    "--sb-pos-pf": "#FFB11B", "--sb-pos-c": "#ff6b6b",
  })) assert.match(css, new RegExp(k + ": *" + v + ";"), k);
  assert.match(css, /--sb-panel:\s*rgba\(12, 14, 16, \.92\);/);
  assert.match(css, /background-size: 24px 24px;/);
});

test("hiçbir oyun stili tek spora sabit accent yazmaz (accent dışında #FFB11B/#3FB08C geçmez)", () => {
  const rest = css
    .replace(/\.sb-game\.sport-basketball \{[^}]*\}/, "");
  // Mevki rengi PF altın ve tanımı sabit; onun dışında accent hex'i serbest kalmamalı.
  const hits = (rest.match(/#3FB08C/gi) || []).length + (rest.match(/#FFB11B/gi) || []).length;
  assert.equal(hits, 1, "yalnız --sb-pos-pf #FFB11B olabilir");
});

test("hareket azaltma: süreler ~0 olur ve odak halkası accent renginde", () => {
  assert.match(css, /prefers-reduced-motion: reduce/);
  assert.match(css, /animation-duration: \.05ms !important/);
  assert.match(css, /\.sb-game :focus-visible \{\s*outline: 2px solid var\(--sb-accent\);/);
});
