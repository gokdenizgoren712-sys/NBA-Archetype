import test from "node:test";
import assert from "node:assert/strict";
import { formatWhen } from "../src/rankit/formatWhen.js";

test("maç zamanı tarih ve saati bir kez birleştirir", () => {
  const shown = formatWhen("2026-09-21T20:30:00+03:00");
  assert.match(shown.date, /^\d{2} [A-Za-z]{3,4} 2026$/);
  assert.match(shown.time, /^\d{2}:\d{2}$/);
  assert.equal(shown.full, `${shown.date} · ${shown.time}`);
});

test("eksik veya geçersiz maç zamanı güvenli biçimde döner", () => {
  assert.deepEqual(formatWhen(null), { date: "", time: "", full: "" });
  assert.deepEqual(formatWhen("not-a-date"), { date: "not-a-date", time: "", full: "not-a-date" });
});

test("saati bilinmeyen eski maç her saat diliminde aynı günü gösterir, saat yazmaz", () => {
  // API date_only: starts_at öğlen UTC. Yerel biçim Istanbul'da 15:00, Honolulu'da 02:00 gösterirdi;
  // gün değişmemeli ve uydurma saat çıkmamalı.
  const startsAt = "2004-12-09T12:00:00Z";
  const shown = formatWhen(startsAt, true);
  assert.deepEqual(shown, { date: "09 Dec 2004", time: "", full: "09 Dec 2004" });
  for (const zone of ["Europe/Istanbul", "America/Chicago", "Pacific/Honolulu", "Pacific/Auckland"]) {
    const previous = process.env.TZ;
    process.env.TZ = zone;
    try {
      assert.equal(formatWhen(startsAt, true).full, "09 Dec 2004", zone);
    } finally {
      process.env.TZ = previous;
    }
  }
});

test("date_only verilmeyen maç eskisi gibi yerel tarih + saat gösterir", () => {
  const shown = formatWhen("2026-09-21T20:30:00+03:00", false);
  assert.match(shown.time, /^\d{2}:\d{2}$/);
});
