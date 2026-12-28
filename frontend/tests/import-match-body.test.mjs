import test from "node:test";
import assert from "node:assert/strict";
import { buildImportBody } from "../src/pages/admin/importMatchBody.js";

const FORM = { sofascore_event_id: "", sport: "Basketball", competition: "NBA", home_team: " Houston Rockets ",
  away_team: "San Antonio Spurs", home_score: "81", away_score: "80", local_date: "2004-12-09", local_time: "",
  timezone: "America/Chicago", venue: "Toyota Center", home_lineup: "Tracy McGrady, 1\nYao Ming\n\n", away_lineup: "" };

test("saat boşsa saat dilimi gönderilmez: maç yalnız tarihle kaydedilir", () => {
  const body = buildImportBody(FORM, false);
  assert.equal(body.local_date, "2004-12-09");
  assert.equal("local_time" in body, false);
  assert.equal("timezone" in body, false);
  assert.equal(body.home_team, "Houston Rockets");
  assert.deepEqual([body.home_score, body.away_score], [81, 80]);
});

test("saat verilirse saat dilimi de gider", () => {
  const body = buildImportBody({ ...FORM, local_time: "19:30" }, true);
  assert.equal(body.local_time, "19:30");
  assert.equal(body.timezone, "America/Chicago");
  assert.equal(body.dry_run, true);
});

test("kadro satırları ad ve isteğe bağlı forma numarasına ayrılır, boş kadro gönderilmez", () => {
  assert.deepEqual(buildImportBody(FORM, false).lineup, {
    home: [{ name: "Tracy McGrady", shirt_no: 1 }, { name: "Yao Ming" }], away: [] });
  assert.equal("lineup" in buildImportBody({ ...FORM, home_lineup: "" }, false), false);
});

test("sıfır skor 0 olarak gider, boş skor hiç gönderilmez; Sofascore kimliği sayıya çevrilir", () => {
  const zero = buildImportBody({ ...FORM, home_score: "0", away_score: "", sofascore_event_id: " 777 " }, false);
  assert.equal(zero.home_score, 0);
  assert.equal("away_score" in zero, false);
  assert.equal(zero.sofascore_event_id, 777);
});
