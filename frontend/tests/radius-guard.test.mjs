// Köşe dili koruması: kart/panel 6px (--radius-frame), kontrol 4px (--radius); yalnız 999px/50% yuvarlak.
// İstisna: oyuncu ticaret kartı (.pcard*) ve RankIt (src/rankit, src/arcade) — DESIGN.md "Cut corner + holo belong to the player card only".
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const SRC = path.resolve(import.meta.dirname, "../src");
const SKIP = [path.join(SRC, "rankit") + path.sep, path.join(SRC, "arcade") + path.sep];
const MAX = 6;

function* walk(d) {
  for (const f of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, f.name);
    if (f.isDirectory()) yield* walk(p);
    else if (/\.(css|jsx|js)$/.test(f.name) && !SKIP.some((s) => p.startsWith(s))) yield p;
  }
}
const bigPx = (v) => [...v.matchAll(/(\d+(?:\.\d+)?)px/g)].some((m) => +m[1] > MAX && +m[1] !== 999);

test("6px üstü border-radius yok (istisnalar dışında)", () => {
  const hits = [];
  for (const p of walk(SRC)) {
    const rel = path.relative(SRC, p);
    let s = fs.readFileSync(p, "utf8");
    if (p.endsWith(".css")) {
      s = s.replace(/\/\*[\s\S]*?\*\//g, "");
      for (const m of s.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
        if (/\.pcard/.test(m[1])) continue;
        for (const r of m[2].matchAll(/border(?:-\w+)*-radius:\s*([^;}]+)/g)) if (bigPx(r[1])) hits.push(`${rel}: ${m[1].trim().slice(0, 40)} { ${r[0]} }`);
      }
    } else {
      s.split("\n").forEach((line, i) => {
        for (const r of line.matchAll(/borderRadius:\s*("[^"]*"|\d+(?:\.\d+)?)/g)) {
          const v = r[1].startsWith('"') ? r[1] : r[1] + "px";
          if (bigPx(v)) hits.push(`${rel}:${i + 1} ${r[0]}`);
        }
        if (/\brounded-(lg|xl|2xl|3xl)\b/.test(line)) hits.push(`${rel}:${i + 1} tailwind rounded`);
        for (const r of line.matchAll(/rounded-\[(\d+(?:\.\d+)?px)\]/g)) if (bigPx(r[1])) hits.push(`${rel}:${i + 1} ${r[0]}`);
      });
    }
  }
  assert.deepEqual(hits, [], "Token kullan: var(--radius-frame) kart/panel, var(--radius) kontrol, 999px/50% yuvarlak:\n" + hits.join("\n"));
});
