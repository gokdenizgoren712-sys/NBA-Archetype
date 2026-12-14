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
