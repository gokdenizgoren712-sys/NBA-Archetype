// Guess → Predictions altına taşındı: menü, breadcrumb, yönlendirme ve tek-aktif-öğre kuralı.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { NAV, sectionOf, crumbsFor, isActive } from "../src/components/shell/nav.js";

const here = dirname(fileURLToPath(import.meta.url));
const items = NAV.games.flatMap((g) => g.items);
const NEW = "/basketball/game/predictions/guess";

test("Play altında ayrı Guess yok, Predictions grubunda Season picks var", () => {
  const play = NAV.games.find((g) => g.title === "Play");
  assert.ok(!play.items.some((i) => i.label === "Guess" || i.to === "/basketball/guess"));
  const pred = NAV.games.find((g) => g.title === "Predictions");
  assert.ok(pred.items.some((i) => i.to === NEW && i.label === "Season picks"));
});

test("yeni yolda tek öğe aktif (Predictions değil, Season picks)", () => {
  for (const p of [NEW, `${NEW}/abc123`]) {
    const on = items.filter((i) => isActive(i, p)).map((i) => i.label);
    assert.deepEqual(on, ["Season picks"], p);
    assert.equal(sectionOf(p), "games");
    assert.deepEqual(crumbsFor(p).map((c) => c.label), ["Games", "Predictions", "Season picks"]);
  }
  assert.deepEqual(items.filter((i) => isActive(i, "/basketball/game/predictions")).map((i) => i.label), ["Predictions"]);
});

test("eski /basketball/guess URL'leri yeni yola yönlendirilir, oda kimliği korunur", () => {
  const app = readFileSync(join(here, "../src/App.jsx"), "utf8");
  assert.match(app, /path="\/basketball\/guess"[^>]*Legacy to="\/basketball\/game\/predictions\/guess"/);
  assert.match(app, /path="\/basketball\/guess\/:roomId"[^>]*GuessRoomRedirect/);
  assert.match(app, /predictions\/guess\/\$\{encodeURIComponent\(roomId\)\}/);
  assert.match(app, /path="\/basketball\/game\/predictions\/guess\/:roomId"[^>]*<Guess/);
});

test("Guess sayfası yeni yolu kullanır, localStorage anahtarları değişmedi", () => {
  const src = readFileSync(join(here, "../src/pages/Guess.jsx"), "utf8");
  assert.doesNotMatch(src, /["`']\/basketball\/guess/);
  assert.match(src, /pa-guess-2026-27-v2/);
  assert.match(src, /pa-guess-keys-v1/);
});

test("Predictions slotları: kart slot genişliğine uyar (container query), × ve sıra no taşmaz", () => {
  const css = readFileSync(join(here, "../src/pages/daily/arcade.css"), "utf8");
  assert.match(css, /\.pl-slot \{[^}]*container-type: inline-size/);
  assert.match(css, /\.pl-slot \.pcard-stage\.pcs \{ --u: calc\(\(100cqw/);
  assert.match(css, /\.pl-slot \{[^}]*aspect-ratio/);
  assert.match(css, /\.pl-n \{ position: absolute/);
  assert.doesNotMatch(css, /\.pl-slot \.pcs-xs \{ --pcs/);
});
