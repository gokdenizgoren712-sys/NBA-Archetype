// Sunucu hata kodları: api/error_codes.json ↔ errors.en.js / errors.tr.js eşlemesi + ayrıştırıcı (errorText).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { errorsEn } from "../src/i18n/errors.en.js";
import { errorsTr } from "../src/i18n/errors.tr.js";
import { DICTS } from "../src/i18n/index.js";
import { translate } from "../src/i18n/core.js";
import { errorText, GENERIC_CODES } from "../src/i18n/apiError.js";

const CODES = JSON.parse(fs.readFileSync(path.resolve(import.meta.dirname, "../../api/error_codes.json"), "utf8"));
const ph = (s) => [...String(s).matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");
// error_codes.json'da Türkçe/ham dosya adı kalan detail'ler: EN değeri okunur İngilizce yazıldı (bilerek farklı).
const EN_DIFFERS = new Set(["blog.not_authorized", "lineups.need_two_players", "players.explore_data_missing", "players.historical_data_missing", "validation.invalid_input"]);

test("her hata kodunun EN ve TR anahtarı var (genel kodlar hariç), yer tutucular eşleşir", () => {
  for (const [code, meta] of Object.entries(CODES)) {
    const k = `err.${code}`;
    if (GENERIC_CODES.has(code)) { assert.equal(errorsEn[k], undefined, k); assert.equal(errorsTr[k], undefined, k); continue; }
    assert.ok(errorsEn[k], `EN eksik: ${k}`);
    assert.ok(errorsTr[k], `TR eksik: ${k}`);
    assert.equal(ph(errorsTr[k]), ph(errorsEn[k]), `yer tutucu farkı: ${k}`);
    if (!EN_DIFFERS.has(code)) assert.equal(errorsEn[k], meta.detail, `EN, error_codes.json detail'inden sapmış: ${k}`);
    if (!EN_DIFFERS.has(code)) assert.equal(ph(errorsEn[k]), ph(meta.detail));
  }
  // sözlükte olup json'da olmayan (eski) anahtar kalmasın
  for (const k of Object.keys(errorsEn)) assert.ok(CODES[k.slice(4)], `json'da yok: ${k}`);
});

const tIn = (lang) => (key, vars) => translate(DICTS, lang, key, vars);

test("errorText: code+params → seçili dilde metin", () => {
  const body = { detail: "Password must be 8–128 characters", code: "auth.password_length", params: { password_min: 8, password_max: 128 } };
  assert.equal(errorText(tIn("en"), body), "Password must be 8–128 characters");
  assert.equal(errorText(tIn("tr"), body), "Parola 8–128 karakter olmalı");
});

test("errorText: bilinmeyen code → detail", () => {
  assert.equal(errorText(tIn("tr"), { detail: "Something new", code: "brand.new_code" }), "Something new");
});

test("errorText: code yok → detail; eski {detail:{message}} → message; gövde yok → undefined", () => {
  assert.equal(errorText(tIn("tr"), { detail: "Plain error" }), "Plain error");
  assert.equal(errorText(tIn("tr"), { detail: { code: "x", message: "Legacy" } }), "Legacy");
  assert.equal(errorText(tIn("tr"), undefined), undefined);
  assert.equal(errorText(tIn("tr"), {}), undefined);
});

test("errorText: genel kod → sunucu detail'i (TR'de de)", () => {
  for (const code of GENERIC_CODES) assert.equal(errorText(tIn("tr"), { detail: "Dynamic server text", code }), "Dynamic server text");
});

test("errorText: validation.invalid_input → genel metin (detail Pydantic listesi olsa da)", () => {
  const body = { detail: [{ loc: ["body", "x"], msg: "bad" }], code: "validation.invalid_input" };
  assert.match(errorText(tIn("en"), body), /not valid/);
  assert.match(errorText(tIn("tr"), body), /geçersiz/);
});
