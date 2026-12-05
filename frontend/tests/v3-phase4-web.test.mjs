/* RankIt v3 Faz 4 — web kontrolü (1440). Tarayıcıdaki kabul ölçümü
   scripts/rankit-web-focus-audit.js ile misafir + girişli yapıldı (Home,
   Discover, Activity, Lists, Hunt, People, Search, Profile, Settings, Shelf,
   Card, Competition, Heat, Reviews, Inspector üç sekme, bildirimler, kalkan,
   kayıt anı, kart görünüşü): her kontrolde altın 2px halka, 36px altı yok.
   Bu test kuralların geri kaymasını tutar. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..", "src", "rankit", "web");
const read = (f) => readFileSync(join(web, f), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const v3 = read("rankit-v3.css");
const all = readdirSync(web).filter((f) => f.endsWith(".css")).map((f) => [f, read(f)]);

test("genel odak halkası altın; halka rengi altın dışında hiçbir yerde değil", () => {
  assert.match(read("rankit-web.css"), /\.riw :focus-visible \{ outline: 2px solid var\(--ri-focus\);/);
  for (const [f, css] of all) {
    for (const m of css.matchAll(/outline:\s*([^;}]+)/g)) {
      const v = m[1].trim();
      if (/^(none|0)$/.test(v)) continue;
      assert.match(v, /var\(--ri-focus|var\(--accent\)|#ffb11b/i, `${f}: outline ${v}`);
    }
  }
});

test("halkayı kaldıran kurallar yalnız klavyeyle odaklanmayan kapsayıcılarda", () => {
  const allowed = [
    '.riw-insp [tabindex="-1"]:focus', '.riw-moment [tabindex="-1"]:focus', ".riw-sheet:focus",
    ".riw-search input:focus-visible", // halka label'da (:focus-within)
  ];
  for (const [f, css] of all) {
    for (const m of css.matchAll(/([^{}]+)\{[^}]*outline:\s*(none|0)\s*[;}]/g)) {
      const sel = m[1].trim();
      if (!/:focus/.test(sel)) continue;
      assert.ok(allowed.includes(sel), `${f}: ${sel} halkayı kaldırıyor`);
    }
  }
});

test("Faz 4: 36px tıklama alanları (görünüş ve düzen değişmeden)", () => {
  assert.match(v3, /\.riw p a, \.riw \.riw-linkish \{ position: relative; \}/);
  assert.match(v3, /\.riw p a::before, \.riw \.riw-linkish::before \{ content: ""; position: absolute; inset: -11px -4px; \}/);
  assert.match(v3, /\.riw \.riw-entry header button \{ padding: 11px 0; margin: -11px 0; \}/);
  assert.match(v3, /\.riw \.riw-entry header button::after \{ content: none; \}/);
  assert.match(v3, /\.riw \.riw-entry header button:focus-visible \{ outline-offset: -9px; \}/);
  assert.match(v3, /\.riw \.riw-heat-range \{ height: 36px; margin: -2px 0 -6px; \}/);
  assert.match(v3, /\.riw \.riw-set-row select \{ min-height: 36px; \}/);
});

test("kabul betiği repoda: ±17.5px yoklama, tabindex=-1 hariç, altın halka", () => {
  const audit = readFileSync(join(here, "..", "scripts", "rankit-web-focus-audit.js"), "utf8");
  assert.match(audit, /function rankitWebAudit\(scope = "\.riw"\)/);
  assert.match(audit, /\[cx - 17\.5, cy\], \[cx \+ 17\.5, cy\], \[cx, cy - 17\.5\], \[cx, cy \+ 17\.5\]/);
  assert.match(audit, /e\.getAttribute\("tabindex"\) !== "-1"/);
  assert.match(audit, /rgb\\\(255, 177, 27/);
});
