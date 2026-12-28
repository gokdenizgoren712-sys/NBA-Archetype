import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { en } from "../src/i18n/en.js";
import { tr } from "../src/i18n/tr.js";
import { NAV } from "../src/components/shell/nav.js";
import { FRANCHISE_ENABLED } from "../src/constants/features.js";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const read = (...p) => readFileSync(join(SRC, ...p), "utf8");
const stripComments = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");
const files = [["pages", "daily", "Franchise.jsx"], ...readdirSync(join(SRC, "game", "franchise")).filter((f) => /\.(jsx?)$/.test(f)).map((f) => ["game", "franchise", f])];

test("franchise i18n: every fr_ key used exists in en and tr, tables are in lockstep", () => {
  const used = new Set();
  for (const f of files) for (const m of read(...f).matchAll(/\b(fr_[a-z0-9_]+)/g)) {
    const k = m[1];
    if (k === "fr_tier_") ["star_upside", "quality_starter", "solid_starter", "role_player", "unknown"].forEach((x) => used.add(k + x));
    else if (k === "fr_aging_") ["real", "curve", "retired"].forEach((x) => used.add(k + x));
    else used.add(k);
  }
  assert.ok(used.size > 40);
  for (const k of used) { assert.ok(en[k], `en missing ${k}`); assert.ok(tr[k], `tr missing ${k}`); }
  assert.deepEqual(Object.keys(en).filter((k) => k.startsWith("fr_")).sort(), Object.keys(tr).filter((k) => k.startsWith("fr_")).sort());
});

test("franchise UI text is English outside the language tables; every user-facing string comes through t()", () => {
  for (const f of files) assert.doesNotMatch(stripComments(read(...f)), /[ğüşıİöçĞÜŞÖÇ]/, `${f.join("/")} has Turkish text`);
});

test("no game logic on the client: no randomness, results only from the server", () => {
  for (const f of files) {
    const src = stripComments(read(...f));
    assert.doesNotMatch(src, /Math\.random|crypto\.getRandomValues/, `${f.join("/")} uses randomness`);
  }
  const page = read("pages", "daily", "Franchise.jsx");
  for (const a of ["draft_pick", "sim_block", "series_tactic", "next_season", "set_roster"]) assert.match(page, new RegExp(a));
  assert.match(page, /\/franchise\/new/); assert.match(page, /\/franchise\/mine/);
  assert.doesNotMatch(page, /\b(80|FRANCHISE_CAP)\b/);                       // maaş tavanı API'den (view.cap)
});

test("route, nav item (Play group) and breadcrumb are wired — behind FRANCHISE_ENABLED", () => {
  assert.match(read("App.jsx"), /\/basketball\/game\/franchise"[^>]*FRANCHISE_ENABLED \? <Franchise \/> : <Navigate to="\/basketball\/game"/);
  const play = NAV.games.find((g) => g.title === "Play").items;
  const has = play.some((i) => i.to === "/basketball/game/franchise" && i.label === "Franchise" && i.icon === "franchise");
  assert.equal(has, FRANCHISE_ENABLED, "nav item follows the flag");
  assert.equal(FRANCHISE_ENABLED, false, "release cut 2026-12-19: Franchise hidden");
  assert.ok(NAV.games[0].items[0].exclude.includes("/basketball/game/franchise"));
  assert.match(read("components", "shell", "nav.js"), /game\\\/franchise\$\/, \["Play", "Franchise"\]/);
});

test("saved run goes through try/catch storage helpers; touch targets and reduced motion are handled in CSS", () => {
  const page = read("pages", "daily", "Franchise.jsx");
  assert.match(page, /try \{ return parseSavedRun\(localStorage\.getItem/); assert.match(page, /try \{ if \(r\) localStorage\.setItem/);
  const css = readFileSync(join(SRC, "game", "franchise", "franchise.css"), "utf8");
  assert.match(css, /prefers-reduced-motion: reduce/);
  assert.match(css, /\.fr-tactics button \{[^}]*min-height: 44px/);
  assert.match(css, /scroll-snap-type: x mandatory/);                         // mobil draft: kaydırılan tek kart
});

test("Duel bond component is shared, not copied", () => {
  assert.match(read("game", "franchise", "RosterBoard.jsx"), /from "\.\.\/duel\/BondLayer"/);
  assert.match(read("game", "duel", "MatchBoard.jsx"), /from "\.\/BondLayer"/);
  assert.match(read("game", "franchise", "SeasonScreens.jsx"), /from "\.\.\/duel\/TeamBadge"/);
});

test("mobile run map goes compact on active screens only", () => {
  const page = read("pages", "daily", "Franchise.jsx");
  assert.match(page, /compact=\{mobile && \["draft", "roster", "regular", "playoffs"\]\.includes\(view\.phase\)\}/);
  assert.match(readFileSync(join(SRC, "game", "franchise", "franchise.css"), "utf8"), /\.fr-map\.compact li \{[^}]*min-height: 48px/);
});
