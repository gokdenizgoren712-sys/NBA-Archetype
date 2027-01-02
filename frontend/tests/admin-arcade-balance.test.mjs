// Admin › Arcade balance: sayfa rota + sekmeyle bağlı, bayrak/bant metinleri sunucu sözleşmesiyle uyumlu, radius kuralı.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const src = (p) => fs.readFileSync(path.resolve(import.meta.dirname, "../src", p), "utf8");

test("rota ve admin sekmesi bağlı", () => {
  assert.match(src("App.jsx"), /path="\/admin\/arcade-balance"\s+element=\{<ArcadeBalance \/>\}/);
  assert.match(src("pages/admin/AdminLayout.jsx"), /to: "\/admin\/arcade-balance"/);
});

test("sayfa uç noktayı 7/30 günle çağırır ve dört bayrak durumunu çizer", () => {
  const s = src("pages/admin/ArcadeBalance.jsx");
  assert.match(s, /\/admin\/arcade-balance\?days=\$\{days\}/);
  assert.deepEqual([...s.matchAll(/\[7, 30\]/g)].length, 1);
  for (const f of ["ok", "warn", "bad", "insufficient"]) assert.match(s, new RegExp(`\\b${f}: \\{ c: "(?:#|var\\()`));
  assert.match(s, /Insufficient data/);
});

test("sayfa deste bileşimini açıkça belirtir (sunucu notu gösterilir)", () => {
  assert.match(src("pages/admin/ArcadeBalance.jsx"), /d\.duel\.note/);
});
