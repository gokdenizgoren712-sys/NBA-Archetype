/* i18n: EN/TR anahtar eşliği, boş değer yok, yer tutucular aynı, menü etiketleri çevrili, çekirdek mantık. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { PAIRS, DICTS } from "../src/i18n/index.js";
import { NAV, CRUMBS, SECTION_LABEL } from "../src/components/shell/nav.js";
import {
  detectLang, translate, translatePlural, labelKey, translateLabel, interpolate, fmtPct, fmtNumber, splitTemplate,
} from "../src/i18n/core.js";

const vars = (s) => [...String(s).matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");

for (const [name, [en, tr]] of Object.entries(PAIRS)) {
  test(`i18n/${name}: EN ve TR anahtar kümesi aynı`, () => {
    const a = Object.keys(en), b = Object.keys(tr);
    assert.deepEqual(a.filter((k) => !(k in tr)), [], "TR'de eksik anahtar");
    assert.deepEqual(b.filter((k) => !(k in en)), [], "EN'de eksik anahtar");
  });
  test(`i18n/${name}: boş değer yok, yer tutucular aynı`, () => {
    for (const k of Object.keys(en)) {
      assert.ok(typeof en[k] === "string" && en[k].trim(), `EN boş: ${k}`);
      assert.ok(typeof tr[k] === "string" && tr[k].trim(), `TR boş: ${k}`);
      assert.equal(vars(tr[k]), vars(en[k]), `yer tutucu farkı: ${k}`);
    }
  });
}

test("i18n: alanlar arasında anahtar çakışması yok", () => {
  const seen = new Map();
  for (const [name, [en]] of Object.entries(PAIRS)) {
    for (const k of Object.keys(en)) {
      assert.ok(!seen.has(k), `${k}: ${seen.get(k)} ve ${name} aynı anahtarı tanımlıyor`);
      seen.set(k, name);
    }
  }
});

test("menü, breadcrumb ve bölüm etiketlerinin hepsi iki dilde çevrili", () => {
  const labels = new Set(Object.values(SECTION_LABEL));
  for (const sec of Object.values(NAV)) for (const g of sec) {
    labels.add(g.title);
    for (const it of g.items) { labels.add(it.label); (it.kids || []).forEach((k) => labels.add(k.label)); }
  }
  for (const [, val] of CRUMBS) {
    if (typeof val === "function") continue;     // dinamik (oyuncu adı, admin alt başlığı) çevrilmez
    val.forEach((l) => labels.add(l));
  }
  for (const l of ["More", "Sign out", "Privacy", "Terms", "Community Guidelines", "Contact", "Affiliate Disclosure"]) labels.add(l);
  const missing = [...labels].filter((l) => !(labelKey(l) in DICTS.en) || !(labelKey(l) in DICTS.tr));
  assert.deepEqual(missing, [], "çevirisi olmayan etiket");
});

test("detectLang: kayıtlı seçim > tarayıcı > EN", () => {
  assert.equal(detectLang("tr", "en-US"), "tr");
  assert.equal(detectLang("en", "tr-TR"), "en");
  assert.equal(detectLang(null, "tr-TR"), "tr");
  assert.equal(detectLang(null, "tr"), "tr");
  assert.equal(detectLang(null, "de-DE"), "en");
  assert.equal(detectLang("fr", "tr-TR"), "tr", "geçersiz kayıt yok sayılır");
  assert.equal(detectLang(null, undefined), "en");
  assert.equal(detectLang(null, "trx"), "en", "yalnız tr / tr-* eşleşir");
});

test("translate: dil → EN → anahtar; bilinmeyen dil EN'e düşer (TR'ye değil)", () => {
  const d = { en: { a: "Hello {n}", only_en: "Only" }, tr: { a: "Merhaba {n}" } };
  assert.equal(translate(d, "tr", "a", { n: 2 }), "Merhaba 2");
  assert.equal(translate(d, "tr", "only_en"), "Only");
  assert.equal(translate(d, "xx", "a", { n: 1 }), "Hello 1");
  const missing = [];
  assert.equal(translate(d, "en", "nope", null, (k) => missing.push(k)), "nope");
  assert.deepEqual(missing, ["nope"]);
  assert.equal(interpolate("{x} {y}", { x: 1 }), "1 {y}", "verilmeyen değişken yerinde kalır");
});

test("translatePlural: EN tekil/çoğul, TR tek biçim", () => {
  assert.equal(translatePlural(DICTS, "en", "shell.saved_rosters", 1), "1 saved roster");
  assert.equal(translatePlural(DICTS, "en", "shell.saved_rosters", 3), "3 saved rosters");
  assert.equal(translatePlural(DICTS, "tr", "shell.saved_rosters", 1), "1 kayıtlı kadro");
  assert.equal(translatePlural(DICTS, "tr", "shell.saved_rosters", 5), "5 kayıtlı kadro");
});

test("labelKey / translateLabel", () => {
  assert.equal(labelKey("Higher / Lower"), "nav.higher_lower");
  assert.equal(translateLabel(DICTS, "tr", "Settings"), "Ayarlar");
  assert.equal(translateLabel(DICTS, "tr", "Nikola Jokić"), "Nikola Jokić", "çevirisi olmayan etiket aynen döner");
});

test("sayı/yüzde biçimi dile göre; geçersiz değer tire", () => {
  assert.equal(fmtNumber("tr", 1234.5), "1.234,5");
  assert.equal(fmtNumber("en", 1234.5), "1,234.5");
  assert.match(fmtPct("tr", 0.45), /^%45$/);
  assert.equal(fmtPct("en", 0.45), "45%");
  assert.equal(fmtNumber("en", "abc"), "—");
});

test("splitTemplate: değişkenler tek indekste, sıra dile göre serbest", () => {
  assert.deepEqual(splitTemplate("A {x} B {y}"), ["A ", "x", " B ", "y", ""]);
  assert.deepEqual(splitTemplate("{y} sonra {x}"), ["", "y", " sonra ", "x", ""]);
});

// ── Kapsam: çevrilen rotalar ve sabit metin bekçisi ─────────────────────────
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { contentLang, TRANSLATED_ROUTES } from "../src/i18n/coverage.js";

const here = dirname(fileURLToPath(import.meta.url));
const read = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

test("contentLang: çevrilmiş rotada seçili dil, çevrilmemişte en (noktalı İ'yi önler)", () => {
  assert.equal(contentLang("/", "tr"), "tr");
  assert.equal(contentLang("/settings", "tr"), "tr");
  assert.equal(contentLang("/login/", "tr"), "tr");
  assert.equal(contentLang("/basketball/players", "tr"), "tr");
  assert.equal(contentLang("/basketball/players/Nikola%20Jokic", "tr"), "tr");
  assert.equal(contentLang("/basketball/ncaa", "tr"), "tr");
  assert.equal(contentLang("/basketball/compare", "tr"), "tr");
  assert.equal(contentLang("/basketball/fantasy/rankings", "tr"), "tr");
  assert.equal(contentLang("/basketball/fantasy", "tr"), "tr");
  assert.equal(contentLang("/basketball/game/deal", "tr"), "tr");
  assert.equal(contentLang("/basketball/game/single", "tr"), "tr");
  assert.equal(contentLang("/basketball/game/friend", "tr"), "tr");
  for (const p of ["/privacy-policy", "/terms-of-service", "/community-guidelines", "/contact", "/affiliate-disclosure"]) assert.equal(contentLang(p, "tr"), "tr");
  assert.equal(contentLang("/rankit", "tr"), "en");   // kapsam dışı
  assert.equal(contentLang("/settings", "en"), "en");
  assert.ok(TRANSLATED_ROUTES.every((re) => re instanceof RegExp));
});

// Çevrilmiş sayfalarda JSX içinde sabit İngilizce metin kalmasın (yeni sabit metin eklemek yasak).
// Sezgisel: "> Büyük harfle başlayan metin <" ve label/title/placeholder/hint/aria-label="Metin".
const TRANSLATED_FILES = [
  ["pages", "Home.jsx"], ["pages", "Login.jsx"], ["pages", "Register.jsx"], ["pages", "ForgotPassword.jsx"],
  ["pages", "ResetPassword.jsx"], ["pages", "ConfirmEmail.jsx"], ["pages", "Settings.jsx"], ["pages", "Profile.jsx"],
  ["pages", "AccountDelete.jsx"], ["components", "auth", "AuthLayout.jsx"], ["components", "GoogleSignIn.jsx"],
  ["components", "TermsBanner.jsx"], ["components", "Footer.jsx"],
  ["components", "shell", "Sidebar.jsx"], ["components", "shell", "MobileDrawer.jsx"], ["components", "shell", "PageBar.jsx"],
  ["components", "shell", "Avatar.jsx"], ["components", "shell", "NotFound.jsx"], ["components", "shell", "ErrorBoundary.jsx"],
  ["components", "shell", "Maintenance.jsx"],
  ["pages", "Players.jsx"], ["pages", "LeaguePlayers.jsx"], ["pages", "PlayerProfile.jsx"],
  ["components", "PlayerCard.jsx"], ["components", "listing", "Listing.jsx"], ["components", "states", "States.jsx"],
  ["pages", "ExploreHub.jsx"], ["pages", "FundamentalsHub.jsx"], ["pages", "Methodology.jsx"], ["pages", "Leaderboard.jsx"],
  ["pages", "Lineups.jsx"], ["pages", "Compare.jsx"], ["pages", "Explore.jsx"], ["pages", "Affinity.jsx"],
  ["pages", "Glossary.jsx"], ["components", "ArchLabel.jsx"], ["pages", "AppAuth.jsx"], ["pages", "About.jsx"], ["components", "RoleImpactChart.jsx"], ["components", "explore", "ExploreHeader.jsx"],
  ["pages", "fantasy", "FantasyAdp.jsx"], ["pages", "fantasy", "FantasyAssistant.jsx"], ["pages", "fantasy", "FantasyDraftPlan.jsx"], ["pages", "fantasy", "FantasyHome.jsx"], ["pages", "fantasy", "FantasyLayout.jsx"], ["pages", "fantasy", "FantasyLeagueAssistant.jsx"], ["pages", "fantasy", "FantasyMethodology.jsx"], ["pages", "fantasy", "FantasyMock.jsx"], ["pages", "fantasy", "FantasyPlayer.jsx"], ["pages", "fantasy", "FantasyRankings.jsx"], ["pages", "fantasy", "FantasySaved.jsx"], ["pages", "fantasy", "FantasySchedule.jsx"], ["pages", "fantasy", "FantasySimulator.jsx"], ["pages", "fantasy", "FantasyTrade.jsx"], ["pages", "fantasy", "FantasyWeek.jsx"], ["pages", "fantasy", "LeagueSettings.jsx"], ["pages", "fantasy", "RosterSourceBar.jsx"], ["pages", "fantasy", "YahooCard.jsx"], ["pages", "fantasy", "ui.jsx"], ["pages", "fantasy", "useFantasy.jsx"], ["pages", "GameModeSelect.jsx"], ["pages", "daily", "ConnPill.jsx"], ["pages", "daily", "Leaderboard.jsx"], ["pages", "daily", "DailyGamesStrip.jsx"], ["pages", "daily", "HigherLower.jsx"], ["pages", "daily", "HLRace.jsx"], ["pages", "daily", "RoomLobby.jsx"], ["pages", "daily", "Chemistry.jsx"], ["pages", "daily", "ChemistryDraft.jsx"], ["pages", "daily", "DailyPlayer.jsx"], ["pages", "daily", "DPDuel.jsx"], ["pages", "daily", "DealOrDunk.jsx"], ["pages", "daily", "DealShowdown.jsx"], ["pages", "daily", "CapSpace.jsx"], ["pages", "daily", "Predictions.jsx"], ["pages", "daily", "PredictionLists.jsx"], ["pages", "Guess.jsx"], ["game", "ui", "ModeSelect.jsx"], ["game", "ModeAboutModal.jsx"], ["game", "RulesSheet.jsx"], ["pages", "OnlineGame.jsx"], ["game", "ui", "OnlineUi.jsx"], ["game", "ui", "RoomUi.jsx"], ["game", "ui", "VersusUi.jsx"], ["game", "ui", "VersusBasketball.jsx"], ["game", "ui", "SetupHub.jsx"], ["game", "ui", "EraStep.jsx"], ["game", "ui", "BoardPreview.jsx"], ["pages", "LineupGame.jsx"], ["game", "ui", "BasketballDraft.jsx"], ["game", "ui", "PoolPanel.jsx"], ["game", "ui", "BoardPanel.jsx"], ["game", "ui", "DraftScreen.jsx"], ["game", "ui", "PillarBars.jsx"], ["game", "ui", "LeaderboardCard.jsx"], ["game", "ui", "ResultStage.jsx"], ["game", "ui", "SeasonResult.jsx"], ["game", "CoachPicker.jsx"], ["game", "SeasonSimPanel.jsx"], ["game", "DraftAnalysis.jsx"], ["game", "PlayoffBracketView.jsx"], ["game", "ChampionModal.jsx"], ["pages", "Blog.jsx"], ["pages", "BlogPost.jsx"], ["pages", "history", "HistoryHub.jsx"], ["pages", "history", "EloPage.jsx"], ["pages", "history", "ScorigamiPage.jsx"], ["pages", "history", "MarginsPage.jsx"], ["pages", "history", "OneOfOnePage.jsx"], ["pages", "history", "WorthWatchingPage.jsx"], ["pages", "history", "GamesRankPage.jsx"], ["pages", "history", "BiggestShotsPage.jsx"], ["pages", "history", "ClosersPage.jsx"], ["pages", "history", "ChampionsPage.jsx"], ["pages", "history", "parts.jsx"], ["pages", "lab", "LabHub.jsx"], ["pages", "lab", "LineupsPage.jsx"], ["pages", "lab", "DuosTriosPage.jsx"], ["pages", "lab", "OnOffPage.jsx"], ["pages", "lab", "ClosingLineupsPage.jsx"], ["pages", "lab", "ArchetypeFitPage.jsx"], ["pages", "lab", "labParts.jsx"], ["pages", "history", "RivalriesPage.jsx"], ["pages", "history", "MilestonesPage.jsx"], ["pages", "history", "RevengePage.jsx"], ["pages", "lab", "AssistNetworkPage.jsx"], ["pages", "lab", "SignatureMovesPage.jsx"], ["pages", "lab", "ShotMapPage.jsx"], ["pages", "lab", "NemesisPage.jsx"], ["pages", "history", "HolidaysPage.jsx"], ["pages", "history", "TimeMachinePage.jsx"], ["pages", "lab", "FreeThrowsPage.jsx"], ["pages", "lab", "ShotQualityPage.jsx"], ["pages", "lab", "RapmPage.jsx"], ["game", "LeaderboardPanel.jsx"], ["game", "PlayerDetailModal.jsx"], ["pages", "SameScreenGame.jsx"], ["pages", "WithAFriendGame.jsx"],
];
const ALLOW_TEXT = new Set(["PRIMARY ARCH", "Yahoo Fantasy", "Google", "PRIMARY", "ARCH", "Admin", "Primary Arch", "RankIt", "EN", "TR", "NBA", "Fundamentals", "PTS", "REB", "AST", "STL", "BLK", "GP", "BPM", "ABCDE"]);
test("çevrilmiş dosyalarda sabit İngilizce JSX metni yok", () => {
  const bad = [];
  for (const f of TRANSLATED_FILES) {
    const code = read(...f).replace(/\/\*[\s\S]*?\*\//g, "").replace(/\{\/\*[\s\S]*?\*\/\}/g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");
    for (const m of code.matchAll(/>\s*([A-Z][A-Za-z' ,.!?·—-]{2,})\s*</g)) if (!ALLOW_TEXT.has(m[1].trim())) bad.push(`${f.join("/")}: >${m[1]}<`);
    for (const m of code.matchAll(/\b(?:label|title|placeholder|hint|aria-label|error)="([A-Z][^"]{2,})"/g)) if (!ALLOW_TEXT.has(m[1])) bad.push(`${f.join("/")}: ${m[0]}`);
  }
  assert.deepEqual(bad, []);
});

// Arketip kısa tanımları: İngilizce sözlük constants/archetypeColors.js ile aynı kalmalı (kopya sapmasın).
test("arch.blurb EN, ARCHETYPE_BLURB ile aynı", async () => {
  const { ARCHETYPE_BLURB } = await import("../src/constants/archetypeColors.js");
  const { archetypeEn } = await import("../src/i18n/archetype.en.js");
  for (const [k, v] of Object.entries(ARCHETYPE_BLURB)) assert.equal(archetypeEn[`arch.blurb.${k}`], v, k);
});

import fs from "node:fs";
import path from "node:path";
// Kullanıcıya görünen metinlerde bitmemiş editör notu kalmasın (yasal sayfalarda "[PLACEHOLDER: …]" vardı).
test("kullanıcıya görünen metinlerde PLACEHOLDER / TODO / FILL IN / YER TUTUCU / DOLDUR / ⚖ notu yok", () => {
  const files = [];
  const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else if (/\.(jsx?|mjs)$/.test(e.name)) files.push(p); } };
  walk(path.resolve(import.meta.dirname, "../src"));
  const bad = [];
  for (const f of files) {
    const code = fs.readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:\\])\/\/.*$/gm, "$1");
    if (code.includes("⚖")) bad.push(`${path.relative(process.cwd(), f)}: ⚖`);
    for (const m of code.matchAll(/\[(?:PLACEHOLDER|TODO|FILL IN|YER TUTUCU|DOLDUR)\b[^\]]*\]?/g)) bad.push(`${path.relative(process.cwd(), f)}: ${m[0].slice(0, 60)}`);
    for (const m of code.matchAll(/(["'`>])\s*(?:PLACEHOLDER|TODO|FILL IN|YER TUTUCU|DOLDUR)\b[^"'`<]*/g)) bad.push(`${path.relative(process.cwd(), f)}: ${m[0].slice(0, 60)}`);
  }
  assert.deepEqual(bad, []);
});

// /nerdy-privacy: girişsiz, rotası var; alt bilgi/yasal menü/sitemap'te bağlantısı YOK; taslak bölümleri sayfada yok.
test("/nerdy-privacy: rota var, hiçbir yerden bağlanmıyor, sitemap'te yok, taslak bölümleri yok", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const src = (...p) => fs.readFileSync(path.join(root, "src", ...p), "utf8");
  assert.match(src("App.jsx"), /path="\/nerdy-privacy"\s+element=\{<NerdyPrivacy \/>\}/);
  for (const f of [["components", "Footer.jsx"], ["pages", "legal", "LegalPageLayout.jsx"], ["components", "shell", "nav.js"]]) assert.doesNotMatch(src(...f), /nerdy-privacy/, f.join("/"));
  assert.doesNotMatch(fs.readFileSync(path.join(root, "..", "api", "main.py"), "utf8"), /nerdy-privacy/);
  const page = src("pages", "legal", "NerdyPrivacy.jsx").replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:\\])\/\/.*$/gm, "$1");
  assert.match(page, /noindex/);
  for (const bad of ["Added later", "Before publishing", "Açılınca eklenecek", "Yayımlamadan önce", "applies to versions that offer sign-in", "giriş özelliği olan sürümler", "Android backup", "Android yedek"]) assert.ok(!page.includes(bad), bad);
});
