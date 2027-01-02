/* RankIt v3 — kozmetik sözleşme (Aşama 19'un BUILD §1 testinin v3 hâli).
   Marka rehberi 2.0 (2026-12-29, Gökdeniz): sitenin siyahı — zemin #0B0B0B
   (--ri-bg), panel #131313, kutu #1A1A1A, yükselmiş #222222, çizgi #262626,
   yazı #F2F2F4 / #A8A8B2 / #8A8A94 (rankit-tokens.css); kart 6px / kontrol 4px,
   mono 12px etiket, en küçük yazı 12px (kart biçimi hariç), yerinde gölge ve
   ortam parıltısı yok, odak halkası altın.
   Değişmeyen: altın bir şeyi İŞARETLER (yıldız, kaş, avatar altın değil);
   MatchCard ve kartın kendi paleti dondurulmuş. Aralık ölçeği (Aşama 19)
   aynen geçerli: kilit 10'luk aralık (§7.3), 7e'nin 60'ı (§19.2), ≤6 mikro. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { pxify } from "./css-units.mjs";
import { join, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..", "src", "rankit");
const walk = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
  d.isDirectory() ? walk(join(dir, d.name)) : [join(dir, d.name)]);
const stripComments = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "");
const sheets = walk(root).filter((f) => f.endsWith(".css")).map((f) => ({ name: relative(root, f), css: pxify(stripComments(readFileSync(f, "utf8"))) }));
const read = (...p) => pxify(readFileSync(join(root, ...p), "utf8"));
const rules = function* (css) {
  for (const m of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) yield { sel: m[1].trim(), body: m[2] };
};
// Eski kart ailesi (.ri-match-card, RANKIT_NEW_CARD kapalıyken) ve kart yuvaları
// dondurulmuş MatchCard'a uyar; v3 onlara dokunmaz.
const FROZEN = /ri-match-(card|art|foot|top|body|teams|score)|ri-card-holo|ri-player-silhouette|card-slot|hero-slot|shelf-slot|riw-read-card/;

const INK = ["#f4edeb", "#cdbfbc", "#ad9c99", "#93817e", "#4d5256"];
const TEXT_OK = new Set([...INK, "#ffb11b", "#17120a", "#3fb08c", "#2f5480", "#5b4fa8", "#9a3f96", "#d43a63", "#f5402e", "#fff", "#ffffff", "#8a6a12"]);
const GAPS = new Set(["0", "7", "9", "11", "13", "16", "18", "22", "26", "34"]);

test("v3 metin rengi yalnız sıcak mürekkep ya da anlamlı jeton", () => {
  const off = [];
  for (const { name, css } of sheets) {
    for (const { sel, body } of rules(css)) {
      if (FROZEN.test(sel)) continue;
      for (const m of body.matchAll(/(?<![-\w])color\s*:\s*(#[0-9a-fA-F]{3,8})\b/g)) {
        let c = m[1].toLowerCase();
        if (c.length === 4) c = "#" + [...c.slice(1)].map((x) => x + x).join("");
        if (!TEXT_OK.has(c)) off.push(`${name} ${sel.slice(-40)} ${c}`);
      }
    }
  }
  assert.deepEqual(off, []);
});

test("v3 zemin hex'leri sıcak yüzey ya da jeton; nötr gri yüzey kalmadı", () => {
  const ok = new Set(["#120a0b", "#0e0708", "#1d1214", "#281a1c", "#321f21", "#f5402e", "#f4edeb", "#ffb11b", "#3fb08c",
    "#17120a", "#d43a63", "#cdbfbc", "#5b4fa8", "#231a3d", "#1f2a18", "#1f6a3f", "#5c2028", "#9a3f96"]);
  const off = [];
  for (const { name, css } of sheets) {
    for (const { sel, body } of rules(css)) {
      if (FROZEN.test(sel)) continue;
      for (const m of body.matchAll(/background(?:-color)?\s*:\s*(#[0-9a-fA-F]{6})\b/g)) {
        const c = m[1].toLowerCase();
        if (!ok.has(c) && !(c === "#e8e4d9" && /riw-moment-swatches/.test(sel))) off.push(`${name} ${sel.slice(-40)} ${c}`);
      }
    }
  }
  assert.deepEqual(off, []);
  const all = sheets.map((s) => s.css).join("\n");
  for (const neutral of ["#090a0b", "#121315", "#151618", "#1a1b1e", "#eceded", "#c9cccd", "#9aa0a6", "#7f868b"]) {
    assert.ok(!all.toLowerCase().includes(neutral), `nötr ${neutral} kaldı`);
  }
});

test("§1.5 Rajdhani yalnız 700, Outfit en çok 500, düz aile yığını yok", () => {
  const off = [];
  for (const { name, css } of sheets) {
    for (const m of css.matchAll(/font\s*:\s*(\d{3})\s+[\d.]+px[^;}]*var\(--font-(logo|sans)\)/g)) {
      if ((m[2] === "logo" && m[1] !== "700") || (m[2] === "sans" && Number(m[1]) > 500)) off.push(`${name} ${m[0].slice(0, 40)}`);
    }
    for (const m of css.matchAll(/\b(Rajdhani|Outfit)\s*,/g)) off.push(`${name} yığın ${m[0]}`);
    for (const m of css.matchAll(/font-weight\s*:\s*(600|800|900)\b/g)) off.push(`${name} ${m[0]}`);
  }
  assert.deepEqual(off, []);
});

test("marka rehberi 2.0 yazı: 12px altında yazı yok; küçük etiketler mono 12px .1em büyük harf", () => {
  const off = [];
  for (const { name, css } of sheets) {
    for (const { sel, body } of rules(css)) {
      if (FROZEN.test(sel)) continue;
      for (const m of body.matchAll(/(?:font\s*:\s*\d{3}\s+|font-size\s*:\s*)([\d.]+)px/g)) {
        if (Number(m[1]) < 12) off.push(`${name} ${sel.slice(-40)} ${m[1]}px`);
      }
      if (/var\(--font-mono\)/.test(body)) {
        assert.match(body, /font\s*:\s*500 12px/, `${sel}: mono etiket 500 12px`);
        assert.match(body, /letter-spacing\s*:\s*\.1em/, `${sel}: mono etiket .1em`);
      }
    }
  }
  assert.deepEqual(off, []);
  // marka rehberi 2.1: üçüncü yazı tipi tek yerde (index.css); RankIt kendi tanımını yapmaz
  assert.doesNotMatch(read("rankit.css"), /--font-mono:\S/);
  assert.match(read("../index.css"), /--font-mono: "JetBrains Mono"/);
});

test("§1.6 aralık ölçeği: yalnız 7·9·11·13·16·18·22·26·34 (mikro ≤6, kilit 10, 7e 60)", () => {
  const off = [];
  for (const { name, css } of sheets) {
    for (const { sel, body } of rules(css)) {
      for (const m of body.matchAll(/(?<![-\w])(?:row-|column-)?gap\s*:\s*([^;}]+)/g)) {
        for (const v of m[1].matchAll(/(\d+(?:\.\d+)?)px/g)) {
          const n = v[1];
          if (GAPS.has(n) || Number(n) <= 6) continue;
          if (n === "10" && /(^|,|\s)(\.rankit-app \.ri-brand|\.riw-lockup)$/.test(sel)) continue;
          if (n === "60" && /riw-moment/.test(sel)) continue;
          off.push(`${name} ${sel.slice(-40)} gap ${n}`);
        }
      }
    }
  }
  assert.deepEqual(off, []);
});

test("v3 köşe: kart 6px, kontrol 4px, yuvarlak öğe 999/50% (mikro, döndürülmüş, kalkan hariç)", () => {
  const off = [];
  for (const { name, css } of sheets) {
    for (const { sel, body } of rules(css)) {
      if (/rotate\(/.test(body) || FROZEN.test(sel)) continue;
      for (const m of body.matchAll(/border-radius\s*:\s*([^;}]+)/g)) {
        const vals = [...m[1].matchAll(/(\d+(?:\.\d+)?)px/g)].map((x) => x[1]);
        if (vals.length !== 1 || /%/.test(m[1])) continue;
        if (!["4", "6", "999"].includes(vals[0]) && Number(vals[0]) > 5) off.push(`${name} ${sel.slice(-40)} ${vals[0]}`);
      }
    }
  }
  assert.deepEqual(off, []);
});

test("v3: ortam parıltısı ve altın hale yok; iki renkli dolgu yok (desen, rampa, perde hariç)", () => {
  const halos = [];
  for (const { name, css } of sheets) {
    for (const { sel, body } of rules(css)) {
      if (FROZEN.test(sel)) continue;
      if (/radial-gradient/.test(body)) halos.push(`${name} ${sel.slice(-40)} radial`);
      for (const m of body.matchAll(/box-shadow\s*:\s*([^;}]+)/g)) {
        const v = m[1].replace(/\s+/g, "");
        if (v.startsWith("inset")) continue;
        if (/rgba\(255,177,27/.test(v) || /0\d+pxvar\(--ri-gold\)/.test(v)) halos.push(`${name} ${sel.slice(-40)} ${m[1].trim()}`);
      }
      for (const m of body.matchAll(/background(?:-image)?\s*:\s*([^;}]*linear-gradient[^;}]*)/g)) {
        const v = m[1];
        // iskelet ışıltısı (yükleme hareketi) dolgu değil
        const ok = /repeating-linear-gradient|#2f5480\s*,\s*#5b4fa8|transparent|,\s*0\)|rgba\([^)]*,\s*0\)/.test(v) || /skeleton/.test(sel);
        if (!ok) halos.push(`${name} ${sel.slice(-40)} ${v.slice(0, 60)}`);
      }
    }
  }
  assert.deepEqual(halos, []);
});

test("v3 gölge: sayfa ve diyaloglar korur, yerinde duranlar gölgesiz", () => {
  const all = sheets.flatMap(({ css }) => [...css.matchAll(/box-shadow\s*:\s*([^;}]+)/g)].map((m) => m[1].replace(/\s+/g, "")));
  assert.ok(all.includes("0-22px80px#000"), "telefon ve 820 sayfası");
  assert.ok(all.includes("026px70pxrgba(0,0,0,.6)"), "diyalog");
  const v3 = stripComments(read("web", "rankit-v3.css"));
  assert.doesNotMatch(v3, /\.riw-sheet,[^{]*\{\s*box-shadow:\s*none/, "web sayfası gölgesini korur");
  assert.match(v3, /\.riw-top \{ background: var\(--ri-bg\); \}/);
  assert.match(v3, /\.riw \{ background: var\(--ri-bg\); \}/);
});

test("yıldızlar mürekkep (tahta), asla altın", () => {
  assert.match(read("rankit.css"), /\.ri-star-glyph>span\{position:absolute;inset:0 auto 0 0;width:var\(--star-fill\);overflow:hidden;color:var\(--ri-ink\)\}/);
  assert.match(read("rankit.css"), /\.ri-stars button\.on\{color:var\(--ri-ink\)\}/);
  assert.match(read("web", "rankit-inspector.css"), /\.riw-rate-glyph > span \{[^}]*color: var\(--ri-ink\); \}/);
  for (const { css } of sheets) assert.doesNotMatch(css, /star[^{]*\{[^}]*color:\s*var\(--ri-gold/);
});

test("§3.1 REVEAL ANYWAY nötr (cümle ink-2, eylem ink-3)", () => {
  assert.match(read("redesign", "CommunityVerdictGate.jsx"), /className="ri-gate-action"[^>]*color: "#a8a8b2"/);
  assert.match(read("redesign", "MatchCard.jsx"), /className="ri-gate-action"[\s\S]{0,200}color: t\.eyebrow/);
});

test("telefon: kaşlar ve avatarlar altın değil; 2a'nın boş eylemi nötr", () => {
  const phone = read("rankit.css");
  assert.match(phone, /\.ri-section-head small,\.ri-page-title small,\.ri-detail-kicker,\.ri-rating-panel>small,\.ri-broadcast>small\{font:500 12px\/1 var\(--font-mono\);letter-spacing:\.1em;color:var\(--ri-ink-3\);text-transform:uppercase\}/);
  assert.match(phone, /\.ri-avatar\{[^}]*color:var\(--ri-ink-2\)\}/);
  assert.match(phone, /\.ri-empty\.is-quiet button\{border:1px solid var\(--ri-line-2\);background:var\(--ri-raised\);color:var\(--ri-ink\)\}/);
  assert.match(read("rankit-v030.css"), /\.rankit-app \.ri-hunt-summary small\{[^}]*color:var\(--ri-ink-3\)[^}]*\}/);
  assert.match(read("RankItPrototype.jsx"), /action="Find a match" onAction=\{\(\) => onNavigate\("Discover"\)\} quiet\/>/);
});

test("telefon zili: nokta yalnız okunmamış varken, heat-5 (web zili gibi)", () => {
  const app = read("RankItPrototype.jsx");
  assert.match(app, /\{unreadAlerts > 0 && <i aria-hidden="true"\/>\}/);
  assert.doesNotMatch(app, /<Bell size=\{19\}\/><i\/>/);
  assert.match(read("rankit.css"), /\.ri-header i\{position:absolute;width:6px;height:6px;border-radius:50%;background:var\(--ri-bad\);right:6px;top:6px\}/);
});
