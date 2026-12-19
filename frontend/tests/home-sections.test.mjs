/* Ana ekran üç giriş (Basketball Analysis / Games / RankIt) ve kabuk bölümleri.
   Futbol 2026-12'de kaldırıldı: nav'da, rotalarda ve ana ekranda iz kalmamalı. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { NAV, sectionOf, crumbsFor, isPlayRoute, SECTION_HOME } from "../src/components/shell/nav.js";

const here = dirname(fileURLToPath(import.meta.url));
const src = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

test("nav: iki bölüm (analysis, games), futbol yok", () => {
  assert.deepEqual(Object.keys(NAV), ["analysis", "games"]);
  const all = JSON.stringify(NAV);
  assert.doesNotMatch(all, /football/i);
  // Fantasy Games bölümünde, scout ligleri Analysis'te
  assert.match(JSON.stringify(NAV.games), /\/basketball\/fantasy/);
  assert.match(JSON.stringify(NAV.analysis), /\/basketball\/euroleague/);
  assert.doesNotMatch(JSON.stringify(NAV.analysis), /\/basketball\/fantasy|\/basketball\/game/);
});

test("sectionOf: oyun + fantezi + liderlik Games, geri kalan basketbol Analysis", () => {
  for (const p of ["/basketball/game", "/basketball/game/online", "/basketball/guess/abc", "/basketball/game/predictions/guess/abc", "/basketball/fantasy/mock", "/leaderboard"])
    assert.equal(sectionOf(p), "games", p);
  for (const p of ["/basketball/players", "/basketball/players/LeBron%20James", "/basketball/lineups", "/basketball/explore", "/basketball/ncaa"])
    assert.equal(sectionOf(p), "analysis", p);
  for (const p of ["/", "/blog", "/profile", "/rankit", "/football/game"])
    assert.equal(sectionOf(p), null, p);
  assert.equal(SECTION_HOME.analysis, "/basketball/players");
  assert.equal(SECTION_HOME.games, "/basketball/game");
});

test("breadcrumb başı bölüm adı", () => {
  assert.deepEqual(crumbsFor("/basketball/fantasy/rankings").map((c) => c.label), ["Games", "Fantasy", "Rankings"]);
  assert.deepEqual(crumbsFor("/basketball/ncaa").map((c) => c.label), ["Basketball Analysis", "NCAA"]);
  assert.equal(isPlayRoute("/football/game/single"), false);
  assert.equal(isPlayRoute("/basketball/game/single"), true);
});

test("ana ekran: üç giriş kartı, futbol yok", () => {
  const h = src("pages", "Home.jsx");
  // Başlıklar artık i18n sözlüğünde (home.en.js); yollar Home.jsx'te kalır.
  const en = src("i18n", "home.en.js");
  for (const t of ['"home.analysis.title": "Basketball Analysis"', '"home.games.title": "Games"', '"home.rankit.title": "RankIt"', "Fantasy Basketball"])
    assert.ok(en.includes(t), t);
  for (const t of ['path: "/basketball/players"', 'path: "/basketball/game"', 'path: "/rankit"'])
    assert.ok(h.includes(t), t);
  assert.doesNotMatch(h, /football|Pitch/i);
});

test("rotalar: futbol sayfaları yok, eski /football linkleri ana ekrana", () => {
  const a = src("App.jsx");
  assert.doesNotMatch(a, /pages\/football|Football\w+ =/);
  assert.match(a, /path="\/football\/\*"\s+element=\{<Navigate to="\/" replace \/>\}/);
  assert.match(a, /path="\/"\s+element=\{<Home \/>\}/);
});
