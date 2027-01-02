// Gönderi takvimi yardımcıları: boş alan null kalır, hafta Pazartesi başlar, dışa aktarma Excel sütunlarını taşır.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { toForm, toPayload, weekDays, exportTable, decodeCsv, errorText, differences, CSV_COLUMNS } from "../src/lib/posts.js";
import { tableToCsv } from "../src/lib/contentCsv.js";

test("form: boş sonuç null gider, 0 kalır, virgüllü sayı okunur", () => {
  const form = toForm({ title: "Fake post", likes: 0, views: null });
  assert.equal(form.likes, "0");
  assert.equal(form.views, "");
  const { body } = toPayload({ ...form, engagement_pct: "6,5" });
  assert.equal(body.likes, 0);
  assert.equal(body.views, null);
  assert.equal(body.engagement_pct, 6.5);
  assert.equal(body.planned_date, null);
});

test("form: başlıksız, http link ve sayı olmayan değer gönderilmez", () => {
  assert.ok(toPayload(toForm({})).error);
  assert.ok(toPayload(toForm({ title: "x", ig_url: "http://a.example" })).error);
  assert.ok(toPayload({ ...toForm({ title: "x" }), views: "many" }).error);
});

test("hafta Pazartesi → Pazar", () => {
  assert.deepEqual(weekDays("2026-12-13"), weekDays("2026-12-07"));
  assert.equal(weekDays("2026-12-13")[0], "2026-12-07");
  assert.equal(weekDays("2027-01-01")[0], "2026-12-28");
  assert.equal(weekDays("2027-01-01")[6], "2027-01-03");
});

test("dışa aktarma: Excel başlıkları sırayla, formül koruması", () => {
  const csv = tableToCsv(exportTable([{ id: 1, title: "=1+1", planned_date: "2026-12-05", likes: null }]));
  const [head, row] = csv.split("\r\n");
  assert.ok(head.startsWith("#,Tarih,Post,Format,Süre (sn),İzleyici,Takipçi olmayan"));
  assert.ok(row.includes("'=1+1"));
});

test("dışa aktarımın her sütununu sunucudaki ayrıştırıcı tanır", () => {
  const py = readFileSync(new URL("../../src/content/posts_csv.py", import.meta.url), "utf8");
  const norm = (s) => s.replace(/İ|I|ı/g, "i").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "");
  for (const [field, label] of CSV_COLUMNS) assert.ok(py.includes(`"${norm(label)}": "${field}"`), label);
});

test("CSV kodlaması ve hata metni", () => {
  assert.equal(decodeCsv(new Uint8Array([0xc4, 0xb0]).buffer), "İ");
  assert.equal(decodeCsv(new Uint8Array([0xdd]).buffer), "İ");           // windows-1254
  assert.equal(errorText({ detail: [{ loc: ["body", "title"], msg: "required" }] }), "title: required");
});

test("çakışma kutusu yalnız farklı alanları gösterir", () => {
  const mine = { ...toForm({ title: "A", likes: 3 }), caption: "mine" };
  assert.deepEqual(differences(mine, { title: "A", likes: 3, caption: "theirs" }), [["Caption", "theirs"]]);
});
