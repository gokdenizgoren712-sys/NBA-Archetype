import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { hlShareText, hlEndlessShareText, newSeed, recordDaily, readGame, playedToday, shareText } from "../src/lib/arcade.js";

const EN = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "i18n", "games.en.js"), "utf8");   // Faz 5: görünen metin sözlükte
const mem = () => { const m = {}; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; } }; };

test("share text: emoji grid + link, no player names", () => {
  const t = hlShareText(7, 10, [1, 1, 0, 1, 1, 1, 0, 1, 0, 1].map(Boolean));
  assert.match(t, /^Higher\/Lower 7\/10 🟩🟩🟥🟩🟩🟩🟥🟩🟥🟩\nprimaryarch\.net\/basketball\/game\/higher-lower$/);
  assert.match(hlEndlessShareText(12), /streak of 12/);
});

test("seed matches the server regex", () => {
  for (let i = 0; i < 20; i++) assert.match(newSeed(), /^[a-z0-9]{6,24}$/);
});

test("guest streak: consecutive days extend, a gap resets, same day is idempotent", () => {
  const s = mem();
  recordDaily("g", { day: "2026-12-01", score: 6, results: [] }, s);
  recordDaily("g", { day: "2026-12-02", score: 9, results: [] }, s);
  assert.equal(readGame("g", s).streak, 2);
  recordDaily("g", { day: "2026-12-02", score: 1, results: [] }, s);
  assert.equal(readGame("g", s).last.score, 9);
  recordDaily("g", { day: "2026-12-05", score: 3, results: [] }, s);
  const g = readGame("g", s);
  assert.equal(g.streak, 1); assert.equal(g.best, 9);
  assert.ok(playedToday("g", "2026-12-05", s)); assert.equal(playedToday("g", "2026-12-06", s), null);
});

test("share falls back to clipboard on desktop", async () => {
  let got = "";
  const r = await shareText("x", { userAgent: "Mozilla Desktop", clipboard: { writeText: async (t) => { got = t; } } });
  assert.equal(r, "copied"); assert.equal(got, "x");
  assert.equal(await shareText("x", { userAgent: "Desktop" }), "failed");
});

test("Higher/Lower page: sends only picks, cards are keyboard-operable, no answer fields read before the pick", () => {
  const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "daily", "HigherLower.jsx"), "utf8");
  // Kartlar sitenin gerçek PlayerCard'ı (oyun modu): tıklama + klavye PlayerCard'ın role=button/onKeyDown'ından gelir.
  assert.match(src, /<PlayerCard size="sm" interactive=\{false\}/);
  assert.match(src, /onClick=\{live \? onPick : undefined\}/);
  const card = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "components", "PlayerCard.jsx"), "utf8");
  assert.match(card, /role=\{!interactive && onClick \? "button"/);
  assert.match(card, /onKeyDown=\{!interactive && onClick/);
  assert.match(src, /\/hl\/answer/);
  assert.doesNotMatch(src, /round\.(left|right)\.value/);
});

test("Chemistry page: five-pick cap, one-try daily wording, result only from the server", () => {
  const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "daily", "Chemistry.jsx"), "utf8");
  assert.match(src, /cur\.length < 5 \? \[\.\.\.cur, name\]/);
  assert.match(EN, /Lock in \(one try\)/);
  assert.match(src, /\/chem\/submit/);
  assert.doesNotMatch(src, /\bp\.score\b/, "puzzle cards must not read a score");
});

test("Daily Player page: combobox semantics, 8 guesses, answer read only from the finished response", () => {
  const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "daily", "DailyPlayer.jsx"), "utf8");
  assert.match(src, /const MAX = 8/);
  assert.match(src, /role="combobox"/);
  assert.match(src, /role="listbox"/);
  assert.match(src, /\/daily\/guess/);
  assert.match(src, /\bdone\.answer\.name/);
  assert.doesNotMatch(src, /r\.answer\b[^;]*setRows/);
});

test("Deal or Dunk page: banker wording, deal/dunk + swap/keep, no value read from closed boxes", () => {
  const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "daily", "DealOrDunk.jsx"), "utf8");
  assert.match(EN, /The Banker offers/);
  assert.match(EN, /Deal or Dunk\?/);
  assert.match(src, /act\("deal"\)/);
  assert.match(src, /act\("dunk"\)/);
  assert.match(src, /act\("swap"\)/);
  assert.match(src, /act\("keep"\)/);
  assert.match(src, /b\.value != null/);
});

test("Deal or Dunk Lineup: warns that only chasing value can lose, gates daily on Classic, shows par", () => {
  const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "daily", "DealOrDunk.jsx"), "utf8");
  assert.match(EN, /Chasing value alone can lose/);
  assert.match(EN, /Finish today's Classic game to unlock Daily Lineup/);
  assert.match(src, /act\("next"\)/);
  assert.match(src, /v\.result\.par/);
  assert.match(EN, /does not count towards your score/);
});

test("PlayerCard: size/interactive/selected/disabled/hidden props, defaults keep today's look", () => {
  const dir = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "components");
  const jsx = readFileSync(join(dir, "PlayerCard.jsx"), "utf8");
  const css = readFileSync(join(dir, "PlayerCard.css"), "utf8");
  assert.match(jsx, /size = "md", interactive = true, selected = false, disabled = false, hidden = false/);
  assert.match(css, /\.pcs-xs \{ --pcs: 0\.46; \}/);
  assert.match(css, /\.pcs-lg \{ --pcs: 1\.18; \}/);
  assert.doesNotMatch(css, /\.pcs[^{]*\{[^}]*transform: scale/, "size must be real layout, not transform: scale");
  // Gizli alanın verisi DOM'a yazılmaz.
  assert.match(jsx, /H\("name"\) \? "\? \? \?" : player\.PLAYER_NAME/);
});

test("rooms lib: code/invite helpers, reconnect backoff, socket url", async () => {
  const r = await import("../src/lib/rooms.js");
  assert.equal(r.roomCode(" ab-c12x9 "), "ABC12");
  assert.equal(r.codeFromSearch("?room=abcde&x=1"), "ABCDE");
  assert.equal(r.codeFromSearch(""), "");
  assert.equal(r.inviteUrl("/basketball/game/chemistry", "ABCDE", "https://primaryarch.net"), "https://primaryarch.net/basketball/game/chemistry?room=ABCDE");
  assert.deepEqual([0, 1, 2, 3, 4, 9].map(r.backoff), [500, 1000, 2000, 4000, 5000, 5000]);
  assert.match(r.wsUrl("ABCDE", "t k"), /\/api\/arcade\/ws\/ABCDE\?token=t%20k$/);
});

test("Chemistry Draft UI: multiplayer tab, invite link opens it, board only sends pick intents", () => {
  const dir = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "pages", "daily");
  const page = readFileSync(join(dir, "Chemistry.jsx"), "utf8");
  const board = readFileSync(join(dir, "ChemistryDraft.jsx"), "utf8");
  assert.match(page, /codeFromSearch\(globalThis\.location\?\.search\) \? "multi"/);
  assert.match(board, /send\(\{ t: "action", a: "pick", name: p\.name \}\)/);
  assert.match(board, /<RoomLobby game="chemistry-draft"/);
  assert.doesNotMatch(board, /\.score\b|\.raw\b.*(?:sort|max)/, "board must not compute results itself");
});

import { readFileSync as _rf } from "node:fs";
test("HL Race: yalnız answer niyeti gönderir, tur açılmadan değer göstermez", () => {
  const src = _rf(new URL("../src/pages/daily/HLRace.jsx", import.meta.url), "utf8");
  assert.match(src, /a: "answer", side/);
  assert.match(src, /rev\?\.left_value/);                      // değerler yalnız reveal'den
  assert.doesNotMatch(src, /Math\.random|Date\.now/);          // süre/puan sunucuda
  const hl = _rf(new URL("../src/pages/daily/HigherLower.jsx", import.meta.url), "utf8");
  assert.match(hl, /codeFromSearch/);
});

test("DP Duel: yalnız guess niyeti; rakipler renk ızgarası (durum), ad/değer yok", () => {
  const src = readFileSync(new URL("../src/pages/daily/DPDuel.jsx", import.meta.url), "utf8");
  assert.match(src, /a: "guess", name/);
  assert.match(src, /o\?\.grid/);                                   // rakip: ızgara
  assert.doesNotMatch(src, /others\[[^\]]*\]\.(me|guess|cells)/);
  const dp = readFileSync(new URL("../src/pages/daily/DailyPlayer.jsx", import.meta.url), "utf8");
  assert.match(dp, /codeFromSearch/);
});

test("Deal Showdown: yalnız niyet gönderir, kapalı kutu değeri istemcide hesaplanmaz; M3 CSS sınıfı Deal ızgarasıyla çakışmaz", () => {
  const src = readFileSync(new URL("../src/pages/daily/DealShowdown.jsx", import.meta.url), "utf8");
  assert.match(src, /a, box/);
  assert.doesNotMatch(src, /Math\.random|overall_score\s*\*/);
  const css = readFileSync(new URL("../src/pages/daily/arcade.css", import.meta.url), "utf8");
  assert.equal((css.match(/^\.dd-grid \{/gm) || []).length, 1);   // Deal tahtası sınıfı tek tanım
  const dd = readFileSync(new URL("../src/pages/daily/DealOrDunk.jsx", import.meta.url), "utf8");
  assert.match(dd, /codeFromSearch/);
});

test("PlayerCard: oyun kartında SEASON görünür, hidden'da 'season' maskeler, interaktif varsayılan değişmez", () => {
  const src = readFileSync(new URL("../src/components/PlayerCard.jsx", import.meta.url), "utf8");
  assert.match(src, /const gameSeason = !interactive \? player\.SEASON : null/);
  assert.match(src, /H\("season"\)/);
  assert.match(src, /ALL_FIELDS = \[[^\]]*"season"\]/);
  assert.match(src, /season && season !== currentSeason \? season : null/);   // Players/Compare/Profil davranışı aynı
});

test("Daily Player / Duel: öneri listesi alana bağlı (dp-combo) ve tek harfte açılır", () => {
  const css = readFileSync(new URL("../src/pages/daily/arcade.css", import.meta.url), "utf8");
  assert.match(css, /\.dp-combo \{ position: relative; \}/);
  assert.doesNotMatch(css, /\.dp-list \{[^}]*top: 88px/);
  for (const f of ["DailyPlayer.jsx", "DPDuel.jsx"]) {
    const src = readFileSync(new URL(`../src/pages/daily/${f}`, import.meta.url), "utf8");
    assert.match(src, /className="dp-combo"/);
    assert.doesNotMatch(src, /q\.trim\(\)\.length [<>]=? 2/);
  }
});

test("Online modlar: kalp atışı + bağlantı rozetleri (offline/reconnecting) tüm oyun tahtalarında", () => {
  const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  assert.match(read("hooks/useRoom.js"), /HEARTBEAT_MS/);
  assert.match(read("hooks/useRoom.js"), /"t":"ping"/);
  assert.match(read("lib/rooms.js"), /RECONNECT_WINDOW_MS = 180000/);
  for (const f of ["HLRace", "DPDuel", "DealShowdown", "ChemistryDraft"]) {
    const src = read(`pages/daily/${f}.jsx`);
    assert.match(src, /import ConnPill/, f);
    assert.match(src, /<ConnPill player=/, f);
    assert.doesNotMatch(src, /" · offline"/, f);
  }
  const lobby = read("pages/daily/RoomLobby.jsx");
  assert.equal((lobby.match(/rl-banner/g) || []).length, 2);   // lobide ve oyun sırasında
  assert.match(read("pages/daily/arcade.css"), /\.rl-banner/);
});
