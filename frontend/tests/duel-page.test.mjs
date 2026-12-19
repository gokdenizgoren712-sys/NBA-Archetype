import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { en } from "../src/i18n/en.js";
import { tr } from "../src/i18n/tr.js";
import { NAV } from "../src/components/shell/nav.js";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const read = (...p) => readFileSync(join(SRC, ...p), "utf8");
const stripComments = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");   // Türkçe kod yorumları serbest
const duelFiles = readdirSync(join(SRC, "game", "duel")).filter((f) => /\.(jsx?|css)$/.test(f));

test("duel i18n: every key used in code exists in en and tr", () => {
  const used = new Set();
  for (const f of [["pages", "daily", "CardDuel.jsx"], ...duelFiles.filter((x) => x.endsWith("sx")).map((x) => ["game", "duel", x])]) {
    for (const m of read(...f).matchAll(/\b(duel_[a-z_]+)/g)) {
      const k = m[1];
      if (k === "duel_level_") ["easy", "medium", "hard"].forEach((x) => used.add(k + x));
      else if (k === "duel_why_") ["full", "dup", "same_player", "over_cap"].forEach((x) => used.add(k + x));
      else used.add(k);
    }
  }
  assert.ok(used.size > 40);
  for (const k of used) { assert.ok(en[k], `en missing ${k}`); assert.ok(tr[k], `tr missing ${k}`); }
  const enKeys = Object.keys(en).filter((k) => k.startsWith("duel_")), trKeys = Object.keys(tr).filter((k) => k.startsWith("duel_"));
  assert.deepEqual(enKeys.sort(), trKeys.sort());
});

test("duel UI text outside the language tables is English (no Turkish letters)", () => {
  for (const f of duelFiles.filter((x) => x.endsWith("sx")).map((x) => ["game", "duel", x]).concat([["pages", "daily", "CardDuel.jsx"]])) {
    assert.doesNotMatch(stripComments(read(...f)), /[ğüşıİöçĞÜŞÖÇ]/, `${f.join("/")} has Turkish text`);
  }
});

test("salary cap and card values come from the server, never hardcoded in the page", () => {
  const page = read("pages", "daily", "CardDuel.jsx");
  assert.match(page, /salary_cap/);
  assert.doesNotMatch(page, /\b(110|120)\b/);
  assert.match(page, /\/duel\/single/);
  assert.doesNotMatch(read("game", "duel", "MatchBoard.jsx"), /Math\.random/);   // sonuç/RNG yalnız sunucuda
});

test("route, nav item and breadcrumb are wired", () => {
  assert.match(read("App.jsx"), /\/basketball\/game\/duel"[^>]*CardDuel/);
  const play = NAV.games.find((g) => g.title === "Play").items;
  assert.ok(play.some((i) => i.to === "/basketball/game/duel" && i.label === "Card Duel" && i.icon === "duel"));
  assert.ok(NAV.games[0].items[0].exclude.includes("/basketball/game/duel"));
  assert.match(read("components", "shell", "nav.js"), /game\\\/duel\$\/, \["Play", "Card Duel"\]/);
});

test("PlayerCard game mode is opt-in: default render path untouched", () => {
  const src = read("components", "PlayerCard.jsx");
  assert.match(src, /game = null/);
  assert.match(src, /else \{ game = null; \}/);   // interactive kartta game prop'u yok sayılır
  assert.match(src, /\{game \? <GameStats/);
});

test("touch targets: duel buttons are at least 44px", () => {
  const css = readFileSync(join(SRC, "game", "duel", "duel.css"), "utf8");
  for (const sel of [".duel-level button", ".duel-preset", ".duel-add", ".duel-tactics button:not(.ax-btn)"]) {
    const rule = css.split("\n").find((l) => l.startsWith(sel + " {"));
    assert.ok(rule && /(min-height|min-width): 44px/.test(rule), `${sel} needs min 44px`);
  }
});

test("online duel: friend tab, room lobby deck picker, hooks only through the room socket", () => {
  const page = read("pages", "daily", "CardDuel.jsx"), online = read("game", "duel", "OnlineDuel.jsx");
  assert.match(page, /game="card-duel"/);
  assert.match(page, /codeFromSearch/);                       // davet bağlantısı Play a friend sekmesini açar
  assert.match(online, /deckMessage\(ids\)/); assert.match(online, /moveMessage\(mv\)/);
  assert.doesNotMatch(online, /fetch\(|\/duel\/single/);    // online maç REST ile değil oda soketiyle
  assert.match(read("pages", "daily", "RoomLobby.jsx"), /lobbyExtra/);
});
