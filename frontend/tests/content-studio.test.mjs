// Admin Content Studio: CSV sözleşmesi + sayfanın bağlantıları (route, sekme, sunucu uçları).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { csvCell, tableToCsv, csvFilename } from "../src/lib/contentCsv.js";

const here = dirname(fileURLToPath(import.meta.url));
const src = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

const table = {
  key: "top", title: "Top",
  columns: [{ key: "player", label: "Player" }, { key: "pts", label: "PTS", align: "r" }, { key: "tags", label: "Notes" }],
  rows: [{ player: "Nikola Jokić", pts: 31, tags: "TD · SH: REB, AST" }, { player: 'Say "hi", Bob', pts: -4.5, tags: "" }],
};

test("CSV: başlık etiketlerle, satırlar kolon anahtarıyla; virgül/tırnak kaçırılır", () => {
  const lines = tableToCsv(table).split("\r\n");
  assert.equal(lines[0], "Player,PTS,Notes");
  assert.equal(lines[1], 'Nikola Jokić,31,"TD · SH: REB, AST"');
  assert.equal(lines[2], '"Say ""hi"", Bob",-4.5,');
});

test("CSV: eksik değer boş hücre; sayılar bozulmaz, formül gibi başlayan metin etkisizleşir", () => {
  assert.equal(csvCell(null), "");
  assert.equal(csvCell(undefined), "");
  assert.equal(csvCell(0), "0");
  assert.equal(csvCell(-4.5), "-4.5");
  assert.equal(csvCell("-4.5"), "-4.5");
  assert.equal(csvCell("=SUM(A1)"), "'=SUM(A1)");
  assert.equal(csvCell("@cmd"), "'@cmd");
  assert.equal(csvCell("-evil"), "'-evil");
});

test("CSV: boş/eksik tablo çökmez; dosya adı güvenli ve tabloya özel", () => {
  assert.equal(tableToCsv({ columns: [{ key: "a", label: "A" }], rows: [] }), "A");
  assert.equal(tableToCsv(undefined), "");
  assert.equal(csvFilename("Last night", "2026-12-12", table), "primary-arch_last-night_2026-12-12_top.csv");
  assert.equal(csvFilename("Last week", "Dec 6 – Dec 12", { key: "teams" }), "primary-arch_last-week_dec-6-dec-12_teams.csv");
});

test("Sayfa bağlantıları: /admin/content route'u, admin sekmesi, sunucu uçları, Fantasy sözleşmesi", () => {
  const app = src("App.jsx");
  assert.match(app, /path="\/admin\/content"\s+element=\{<ContentStudio \/>\}/);
  assert.match(app, /lazy\(\(\) => import\("\.\/pages\/admin\/ContentStudio"\)\)/);
  assert.match(src("pages/admin/AdminLayout.jsx"), /to: "\/admin\/content", label: "Studio"/);
  const page = src("pages/admin/ContentStudio.jsx");
  for (const path of ["/admin/content/status", "/admin/content/last-night", "/admin/content/last-week",
                      "/admin/content/refresh", "/admin/content/fantasy-week", "/admin/content/fantasy-week/weeks"]) assert.ok(page.includes(path), path);
  assert.match(page, /ContentTable/);
});

test("Kullanıcıya görünen metin İngilizce (Türkçe karakter/söz yok)", () => {
  for (const f of ["pages/admin/ContentStudio.jsx", "components/admin/ContentTable.jsx"]) {
    const text = src(f).split("\n").filter(l => !l.trim().startsWith("//") && !l.includes("//")).join("\n");
    assert.doesNotMatch(text, /[çğıöşüÇĞİÖŞÜ]/, f);
  }
});

test("Fantasy sections → genel tablo: type'a göre hizalama, note korunur", async () => {
  const { fantasyTables } = await import("../src/lib/fantasyTables.js");
  const t = fantasyTables([{ id: "over", title: "T", note: "n", rows: [{ a: 1 }],
    columns: [{ key: "p", label: "P", type: "text" }, { key: "a", label: "A", type: "num" }] }]);
  assert.equal(t[0].key, "over"); assert.equal(t[0].columns[0].align, undefined); assert.equal(t[0].columns[1].align, "r");
});
test("Fantasy sekmesi sections sözleşmesini okur", () => {
  const page = src("pages/admin/ContentStudio.jsx");
  assert.match(page, /sections/); assert.match(page, /fantasyTables/);
});
