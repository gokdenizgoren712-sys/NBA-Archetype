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
// Backend dalında eklenip henüz bu dalda birleşmemiş kodlar: sözlükte olabilir, json'a düşünce normal paritiye girer.
const PENDING_IN_JSON = new Set(["account.password_required", "auth.google_account_mismatch", "auth.google_already_linked", "auth.google_in_use"]);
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
  for (const k of Object.keys(errorsEn)) assert.ok(CODES[k.slice(4)] || PENDING_IN_JSON.has(k.slice(4)), `json'da yok: ${k}`);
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

test("Big Games: düello/franchise/oda kodları dilde çevrilir, detail nesnesi (franchise) code varken yok sayılır", () => {
  const room = { code: "room.not_enough_players", params: { min: 2 }, detail: "Need at least 2 players" };
  assert.equal(errorText(tIn("en"), room), "Need at least 2 players");
  assert.equal(errorText(tIn("tr"), room), "En az 2 oyuncu gerekli");
  const fr = { code: "franchise.roster_full", params: { max: 9 }, detail: { code: "roster_full", message: "Your roster is full (9). Release a player first" } };
  assert.equal(errorText(tIn("tr"), fr), "Kadronuz dolu (9). Önce bir oyuncu bırakın");
  assert.equal(errorText(tIn("tr"), { code: "duel.deck_size", params: { size: 12 }, detail: "x" }), "Deste 12 karttan oluşmalı");
  assert.equal(errorText(tIn("tr"), { detail: { code: "x", message: "Legacy" } }), "Legacy");    // kodsuz eski gövde
});

test("Big Games: her duel./franchise./room./cards. kodunun TR metni İngilizceden farklı (çevrilmiş)", () => {
  const same = Object.keys(CODES).filter((c) => /^(duel|franchise|room|cards)\./.test(c)).filter((c) => errorsTr[`err.${c}`] === errorsEn[`err.${c}`]);
  assert.deepEqual(same, []);
});
