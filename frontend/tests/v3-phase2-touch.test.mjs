/* RankIt v3 Faz 2 — telefon dokunma hedefleri (handoff Phase 2).
   Tarayıcıdaki kabul ölçümü scripts/rankit-touch-probe.js ile yapıldı (375x812,
   Home / Discover / Activity / Profile / Diary / insanlar / ayarlar / çekmece /
   maç sayfası üç sekme: liste boş). Bu test kuralların geri kaymasını tutar. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pxify } from "./css-units.mjs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "rankit");
const read = (...p) => pxify(readFileSync(join(root, ...p), "utf8"));
const phone = read("rankit-v030.css");
const block = phone.slice(phone.indexOf("RankIt v3 Faz 2"));

test("kontroller görünür hâlde en az 44px", () => {
  for (const sel of [".ri-view-toggle button", ".ri-review-acts button", ".ri-reply-acts button", ".ri-replying-to button",
    ".ri-chat-compose button", ".ri-entity-actions button", ".ri-live-lineup-tabs button", ".ri-players-teams button",
    ".ri-filter-pills button", ".ri-auth-switch button", ".ri-review-options select", ".ri-set-row select"]) {
    assert.ok(block.includes(`.rankit-app ${sel}`), sel);
  }
  assert.match(block, /\.ri-filter-panel select\{min-height:44px\}/);
  assert.match(block, /\.rankit-app \.ri-chat-compose button,\.rankit-app \.ri-replying-to button\{min-width:44px\}/);
});

test("takip düğmesi görünür 44 (zemin kenarlığı hilesi yok), 4px, Rajdhani 700 12px", () => {
  assert.match(block, /\.rankit-app \.ri-relationship\{border:0;border-radius:4px;padding:0 14px;font:700 12px\/1 var\(--font-logo\);letter-spacing:\.1em\}/);
  assert.match(read("rankit.css"), /\.rankit-app \.ri-relationship\{min-height:44px;/);
});

test("satır içi sayı bağlantısı: görünüş aynı, 44'lük alan (16px dolgu + negatif boşluk)", () => {
  assert.match(block, /\.rankit-app button\.ri-reviews-link\{padding:16px 4px;margin:-16px -4px;/);
});

test("atlıkarınca noktaları 44px dokunma; düzen düğmesi 4px köşe", () => {
  assert.match(block, /\.rankit-app \.ri-carousel-dots button\{width:44px;height:44px;margin:-10px 0\}/);
  assert.match(phone, /\.rankit-app \.ri-view-toggle button\{position:relative;width:auto;height:32px;padding:0 13px;border-radius:4px;/);
});

test("başlık (2a): kalkan ve zil 44 yuvarlak, aralık 9; dar telefonda NIGHTS gizli ama okunur", () => {
  assert.match(block, /\.rankit-app \.ri-header-tools\{gap:9px\}/);
  assert.match(block, /\.rankit-app \.ri-shield,\.rankit-app \.ri-header-tools>button:not\(\.ri-shield\)\{width:44px;height:44px;padding:0;display:grid;place-items:center;border-radius:999px;background:var\(--ri-panel\);/);
  assert.match(block, /@media \(max-width:419px\)\{\s*\.rankit-app \.ri-streak\{padding:0 9px!important\}\s*\.rankit-app \.ri-streak-word\{position:absolute;width:1px;height:1px;/);
  const streak = read("redesign", "StreakRing.jsx");
  assert.match(streak, /className="ri-streak"\s+role="img"\s+aria-label=\{active \? `Streak: \$\{nights\}/);
  assert.match(streak, /className="ri-streak-word" style=\{\{ font: "500 12px\/1 var\(--font-mono\)", letterSpacing: "\.1em"/);
});

test("düğme ve bağlantı yazısı mono değil (v3: mono yalnız mikro etiket)", () => {
  assert.match(block, /\.rankit-app \.ri-view-toggle button,\.rankit-app \.ri-reply-acts button,\.rankit-app \.ri-first-clubs>button>span\{font-family:var\(--font-logo\);font-weight:700\}/);
  assert.match(read("web", "rankit-v3.css"), /\.riw \.riw-review-actions button \{ font-family: var\(--font-logo\); font-weight: 700; \}/);
});

test("kabul betiği repoda: 20.5px yoklama, MatchCard ayrı", () => {
  const probe = readFileSync(join(root, "..", "..", "scripts", "rankit-touch-probe.js"), "utf8");
  assert.match(probe, /function rankitTouchProbe\(scope = "\.rankit-app"\)/);
  assert.match(probe, /\[cx - 20\.5, cy\], \[cx \+ 20\.5, cy\], \[cx, cy - 20\.5\], \[cx, cy \+ 20\.5\]/);
  assert.match(probe, /card: !!el\.closest\("\[data-match-card\]"\)/);
});
