/* RankIt v3 Faz 3 — Spin & Build (arcade) yeniden stili (RankIt Games v3).
   Tarayıcıdaki kabul turu 390x844'te misafir + girişli yapıldı (tuval 3–16,
   6b, 6c, 12b); bu test kuralların geri kaymasını tutar. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "arcade");
const read = (...p) => readFileSync(join(root, ...p), "utf8");
const code = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/.*$/gm, "$1");
const draft = code(read("basketball", "DraftScreens.jsx"));
const season = code(read("basketball", "SeasonScreens.jsx"));
const surface = code(read("GamesSurface.jsx"));
const css = read("arcade.css").replace(/\/\*[\s\S]*?\*\//g, "");

// Sahip kararı (2026-10-18): overall YALNIZ Discover jokeriyle, oyuncu tablosunun
// en sağına açılan OVR sütununda görünür — handoff'un "overall yok" kuralına istisna.
test("overall yalnız Discover'la, yalnız oyuncu tablosunda (ve o oyuncunun pozisyon panelinde)", () => {
  for (const [name, src] of [["SeasonScreens", season], ["ui", code(read("ui.jsx"))]]) {
    assert.doesNotMatch(src, /overall_score|\bOVR\b/, name);
  }
  assert.equal([...draft.matchAll(/overall_score/g)].length, 1, "tek okuma noktası: ovrOf");
  assert.match(draft, /\{reveal && <b className="ovr">\{ovrOf\(p\)\}<\/b>\}/);
  assert.match(draft, /\{reveal && <span className="ovr">OVR<\/span>\}/);
  assert.match(draft, /\{reveal \? ` · OVR \$\{ovrOf\(p\)\}` : ""\}/);
  assert.match(surface, /const reveal = draft\.discoverActive \|\| ovrSeq === draft\.spinSeq;/);
  assert.match(surface, /<DraftScreen draft=\{draft\} reveal=\{reveal\}/);
});

test("oyuncu satırı: PTS/REB/AST sabit genişlik, sağa yaslı, tabular; maliyet, sonra (Discover'da) OVR", () => {
  assert.match(css, /\.arc-surface \.arc-prow \{[^}]*grid-template-columns: minmax\(0, 1fr\) 38px 38px 38px 46px;/);
  assert.match(css, /\.arc-surface \.arc-prow\.has-ovr \{ grid-template-columns: minmax\(0, 1fr\) 38px 38px 38px 46px 34px; \}/);
  assert.match(css, /\.arc-surface \.arc-prow > b \{[^}]*text-align: right;[^}]*font-variant-numeric: tabular-nums;/);
  assert.match(draft, /<b>\{stat\("PTS"\)\}<\/b>\s*<b>\{stat\("REB"\)\}<\/b>\s*<b>\{stat\("AST"\)\}<\/b>\s*\{salary && <b className="cost">\{price\}%<\/b>\}\s*\{reveal && <b className="ovr">/);
});

test("Discover istatistikleri gizlemez; OVR sütunu açılır ve OVR'a göre sıralanabilir", () => {
  assert.doesNotMatch(draft, /"\?\?"/);
  assert.match(draft, /const stat = \(k\) => num\(p\[k\]\)\.toFixed\(1\);/);
  assert.match(draft, /const sortOptions = reveal \? \[\.\.\.sorts, \["OVR", "OVR"\]\] : sorts;/);
  assert.match(draft, /Overall ratings show in the last column for this roster/);
});

test("bütçe aşımı (6b): satır görünür kalır, dokununca açıklama; motor kuralı değişmedi", () => {
  assert.match(draft, /costs \$\{priceOf\(p\)\}%\. You can spend \$\{Math\.max\(0, draft\.spendCap\)\}% on this pick\./);
  assert.match(css, /\.arc-surface \.arc-prow\.is-over > b\.cost \{ color: var\(--arc-red\); \}/);
});

test("çark (5): Spin başparmak bölgesinde 64px, 1.3 / 0.5+1.4 sn çizelgesi, hareket azaltma", () => {
  assert.match(surface, /const DRAFT_OPTS = \{ autoSpin: false, spinMs: 500, jokerSpinMs: 500 \};/);
  assert.match(draft, /const SEASON_END = 1\.3;\s*const TEAM_START = 0\.5;\s*const TEAM_RUN = 1\.4;/);
  assert.match(draft, /"See the players"/);
  assert.match(draft, /prefers-reduced-motion: reduce/);
  assert.match(css, /\.arc-surface \.arc-cta\.is-spin \{ min-height: 64px;/);
  // "See the players"a basılmadan liste açılmaz; geri tuşu Spin beklerken de onay sorar
  assert.match(surface, /phase === "pick_player" && seenSpin === draft\.spinSeq/);
  assert.match(surface, /const inDraft = \["await_spin",/);
});

test("lig kurulumu (12b) dönen çark yerine şerit + sayaç", () => {
  assert.match(season, /export function LeagueBuild\(\{ progress, label \}\)/);
  assert.match(season, /Teams loaded/);
});

test("v3 oyun dili: 4px köşe, mono 11px etiket, 11px altı yazı yok, yerinde gölge yok", () => {
  assert.match(css, /\.arc-surface \.arc-label \{ font: 500 11px\/1 var\(--arc-mono\); letter-spacing: \.1em; text-transform: uppercase;/);
  for (const m of css.matchAll(/border-radius:\s*([^;]+);/g)) {
    assert.match(m[1].trim(), /^(0|1px|2px|4px|50%|6px 6px 0 0)$/, `köşe ${m[1]}`);
  }
  for (const m of css.matchAll(/font:\s*\d{3}\s+([\d.]+)px/g)) assert.ok(Number(m[1]) >= 11, `yazı ${m[1]}px`);
  // gölge yalnız alt panel ve onayda
  const shadows = [...css.matchAll(/([^{}]+)\{[^}]*box-shadow: 0 [^;]*;/g)].map((m) => m[1].trim());
  assert.deepEqual(shadows, [".arc-surface .arc-sheet", ".arc-surface .arc-dialog"]);
});

test("düğme yazı tipi RankIt'in `.rankit-app button { font: inherit }` kuralına ezilmiyor", () => {
  assert.match(css, /\.arc-surface \.arc-cta \{/);
  assert.match(css, /\.arc-surface \.arc-joker \{/);
  assert.doesNotMatch(css, /^\.arc-(?!surface)[\w-]+[^{]*\{/m, "her bileşen kuralı .arc-surface önekli");
});
