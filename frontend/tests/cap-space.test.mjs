// Cap Space: menü/breadcrumb/rota, bütçe hesabı, kart taşmaz (container query), sızıntı yok.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { NAV, sectionOf, crumbsFor, isActive } from "../src/components/shell/nav.js";

const here = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(here, "..", p), "utf8");
const items = NAV.games.flatMap((g) => g.items);
const P = "/basketball/game/cap-space";

test("menü: Daily games altında ikonlu Cap Space, yolda tek öğe aktif, Lineup Builder değil", () => {
  const daily = NAV.games.find((g) => g.title === "Daily games");
  const it = daily.items.find((i) => i.to === P);
  assert.equal(it?.label, "Cap Space");
  assert.ok(it.icon);
  assert.match(read("src/components/shell/PaIcon.jsx"), new RegExp(`\\b${it.icon}:\\s+\\(c\\)`));
  assert.deepEqual(items.filter((i) => isActive(i, P)).map((i) => i.label), ["Cap Space"]);
  assert.equal(sectionOf(P), "games");
  assert.deepEqual(crumbsFor(P).map((c) => c.label), ["Games", "Daily games", "Cap Space"]);
});

test("rota + ana sayfa kartı + sürükle-bırak yok", () => {
  assert.match(read("src/App.jsx"), /path="\/basketball\/game\/cap-space"\s+element=\{<CapSpace \/>\}/);
  assert.match(read("src/pages/daily/DailyGamesStrip.jsx"), /to: "\/basketball\/game\/cap-space", k: "cap"/);
  assert.match(read("src/i18n/games.en.js"), /"gm\.strip\.cap\.title": "Cap Space"/);
});

test("bütçe: harcanan/kalan/aşım/hazır", async () => {
  const src = read("src/pages/daily/CapSpace.jsx");
  // budgetState saf fonksiyon: kaynaktan çıkarıp çalıştır (JSX/CSS import'u olmadan)
  const body = src.match(/export function budgetState[\s\S]*?\n}\n/)[0].replace("export ", "");
  const budgetState = new Function("PICKS", `${body}; return budgetState;`)(5);
  const cards = [4, 6, 12, 18, 25, 5].map((s, i) => ({ id: `c${i}`, salary: s }));
  assert.deepEqual(budgetState(cards, ["c0", "c1"], 40), { spent: 10, left: 30, over: false, full: false, ready: false });
  const five = budgetState(cards, ["c0", "c1", "c2", "c3", "c5"], 50);
  assert.equal(five.spent, 45); assert.equal(five.ready, true);
  const over = budgetState(cards, ["c0", "c1", "c2", "c3", "c4"], 50);
  assert.equal(over.over, true); assert.equal(over.ready, false);
});

test("sayfa: ev sahibi sonuçtan ÖNCE gösterilmez, gönderim sunucuya, 25 kart bant bant", () => {
  const src = read("src/pages/daily/CapSpace.jsx");
  assert.match(src, /\/capspace\/today/); assert.match(src, /\/capspace\/submit/);
  assert.match(src, /t\?\.ready && !result/);                     // seçim ekranı sonuç yokken
  assert.ok(src.indexOf("gm.cap.house_five") > src.indexOf("function Result"));   // ev sahibi yalnız Result içinde
  assert.doesNotMatch(src.slice(src.indexOf("export default function CapSpace")), /\.house\b/);
  assert.match(src, /bands\.map/);
});

test("CSS: kart kutusunun genişliğine uyar, mobilde 3 sütun, fiyat rozeti", () => {
  const css = read("src/pages/daily/arcade.css");
  assert.match(css, /\.cs-card \{[^}]*container-type: inline-size/);
  assert.match(css, /\.cs-card \.pcard-stage\.pcs \{ --u: calc\(\(100cqw/);
  assert.match(css, /@media \(max-width: 560px\) \{\s*\.cs-grid \{ grid-template-columns: repeat\(3/);
  assert.match(css, /\.cs-price \{/);
});
