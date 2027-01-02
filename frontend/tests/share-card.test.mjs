// Paylaşım kartı yerleşimi: boyutlar, Story güvenli alanı, uzun/aksanlı adların sığması, tablo → kart verisi.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  SIZES, buildCard, fitText, wrapText, periodLabel, defaultMetric, metricColumns, topRows, groupsOf, rowName, rowSub,
  fmtValue, fmtColumn, playerStats,
} from "../src/lib/shareCard.js";

// Sahte ölçüm: punto × 0.55 × harf sayısı
const measure = (t, f) => Array.from(String(t)).length * Number(/(\d+(\.\d+)?)px/.exec(f)[1]) * 0.55;
const long = "Giannis Sina Ugochukwu Antetokounmpo-Şengün Dončić Jokić the Third of Thessaloniki";
const rows = Array.from({ length: 7 }, (_, i) => ({ name: `${long} ${i}`, sub: `MIL vs BOS   ${long}`, value: "123456.7" }));
const player = {
  name: long, meta: `MIL · vs BOS · ${long}`, value: "44", tags: `TD · SH: ${long}`,
  stats: Array.from({ length: 9 }, (_, i) => ({ label: `Stat ${i} ${long}`, value: "12-24" })),
};

function bounds(o) {
  if (o.op !== "text") return [o.x, o.x + o.w, o.y, o.y + o.h];
  const w = measure(o.text, o.font);
  const size = Number(/(\d+(\.\d+)?)px/.exec(o.font)[1]);
  const x = o.align === "right" ? o.x - w : o.x;
  return [x, x + w, o.y - size * 0.75, o.y + size * 0.2];
}

for (const size of Object.keys(SIZES)) {
  for (const kind of ["top5", "player-row"]) {
    for (const rankit of [false, true]) {
      test(`${size} ${kind}${rankit ? " +rankit" : ""}: hiçbir öğe tuvalden ve güvenli alandan taşmaz`, () => {
        const card = buildCard({ kind, size, rankit, title: `${long} ${long}`, period: long, metricLabel: "Fantasy pts", rows, player }, measure);
        assert.equal(card.w, SIZES[size].w);
        assert.equal(card.h, SIZES[size].h);
        const content = card.ops.filter(o => !(o.op === "rect" && (o.w === card.w)));   // zemin ve üst şerit hariç
        for (const o of content) {
          const [x0, x1, y0, y1] = bounds(o);
          assert.ok(x0 >= 60 && x1 <= card.w - 60, `yatay taşma: ${o.text || o.name || o.op} ${x0}..${x1}`);
          assert.ok(y0 >= card.safe.top - 2 && y1 <= card.safe.bottom + 2, `dikey taşma: ${o.text || o.name || o.op} ${y0}..${y1}`);
        }
        assert.ok(card.ops.some(o => o.text === "primaryarch.net"));
        assert.equal(card.ops.some(o => o.name === "rankit"), rankit);
        const pa = card.ops.find(o => o.name === "pa");
        assert.ok(pa);
        if (rankit) {
          const rk = card.ops.find(o => o.name === "rankit");
          assert.equal(rk.h, Math.round((pa.h * 44) / 48));                       // görünen boy eşit
          assert.equal(rk.y + rk.h / 2, pa.y + pa.h / 2);                         // aynı eksen
          assert.ok(card.ops.some(o => o.op === "rect" && o.w === 2 && o.color === "#77736B"));
        }
      });
    }
  }
}

test("Story güvenli alanı üstte ve altta boş", () => {
  assert.ok(SIZES.story.top >= 250 && SIZES.story.bottom >= 320);
});

test("sığdırma: önce küçültür, sonra harf bölmeden keser", () => {
  const mk = (s) => `700 ${s}px x`;
  assert.deepEqual(fitText(measure, "Luka Dončić", 400, mk, 50, 30).text, "Luka Dončić");
  const cut = fitText(measure, "Alperen Şengün".repeat(5), 200, mk, 50, 30);
  assert.ok(cut.text.endsWith("…") && cut.size === 30 && measure(cut.text, cut.font) <= 200);
  const w = wrapText(measure, "a b c d e f g h i j k l m n o p q r s t u v w x y z", 100, mk, 40, 30, 2);
  assert.equal(w.lines.length, 2);
  assert.ok(w.lines.every(l => measure(l, w.font) <= 100));
});

test("dönem satırı sekmeye göre", () => {
  assert.equal(periodLabel({ tab: "night", date: "2026-12-12" }), "Dec 12, 2026");
  assert.equal(periodLabel({ tab: "week", start: "2026-12-06", end: "2026-12-12" }), "Dec 6 – Dec 12, 2026");
  assert.equal(periodLabel({ tab: "fantasy", week: "2026-W50", start: "2026-12-07", end: "2026-12-13" }),
    "Fantasy week 2026-W50 · Dec 7 – Dec 13, 2026");
});

const table = {
  key: "leaders", title: "Weekly average leaders",
  columns: [{ key: "category", label: "Stat" }, { key: "rank", label: "#", align: "r" }, { key: "player", label: "Player" },
    { key: "team", label: "Team" }, { key: "gp", label: "GP", align: "r" }, { key: "avg", label: "Avg", align: "r" }],
  rows: [
    { category: "PTS", rank: 1, player: "A", team: "DEN", gp: 3, avg: 31 },
    { category: "PTS", rank: 2, player: "B", team: "LAL", gp: 4, avg: 29.5 },
    { category: "REB", rank: 1, player: "C", team: "BOS", gp: 3, avg: 14 },
  ],
};

test("tablo → kart: kategori süzme, varsayılan sayı, sıralama, satır metni", () => {
  assert.deepEqual(groupsOf(table), ["PTS", "REB"]);
  assert.equal(defaultMetric(table), "avg");
  assert.deepEqual(metricColumns(table).map(c => c.key), ["gp", "avg"]);
  assert.deepEqual(topRows(table, { group: "PTS", metric: "avg" }).map(r => r.player), ["A", "B"]);
  assert.deepEqual(topRows(table, { metric: "gp", order: "value" }).map(r => r.player), ["B", "A", "C"]);
  assert.equal(rowName({ away: "LAL", home: "BOS" }), "LAL @ BOS");
  assert.equal(rowSub({ player: "A", team: "DEN", opp: "@ GSW", pts: 30, reb: 12, ast: 9 }, "pts"), "DEN @ GSW   12 REB · 9 AST");
  assert.equal(fmtValue(4.5, "delta"), "+4.5");
  assert.equal(fmtValue(null, "avg"), "–");
  assert.deepEqual(playerStats(table, table.rows[0], "avg").map(s => s.label), ["GP"]);
});

test("tek satır kartı her boyutta istatistikleri eksiksiz çizer (kare 6, diğerleri 9)", () => {
  for (const [size, n] of [["feed", 9], ["story", 9], ["square", 6]]) {
    const card = buildCard({ kind: "player-row", size, title: "Top performances", period: "Dec 12, 2026", metricLabel: "GmSc", player }, measure);
    assert.equal(card.ops.filter(o => o.text === "12-24").length, n, size);
  }
});

test("ondalıklı sütunda bütün değerler aynı basamakla; tam sayı sütunu tam kalır", () => {
  const rows = [{ avg: 40.2, gp: 3, delta: 4.25 }, { avg: 36, gp: 4, delta: -2 }, { avg: 33.9, gp: 3, delta: 0 }];
  assert.deepEqual(rows.map(r => fmtColumn(r.avg, "avg", rows)), ["40.2", "36.0", "33.9"]);
  assert.deepEqual(rows.map(r => fmtColumn(r.gp, "gp", rows)), ["3", "4", "3"]);
  assert.deepEqual(rows.map(r => fmtColumn(r.delta, "delta", rows)), ["+4.25", "-2.00", "0.00"]);
  assert.equal(fmtColumn("12-24", "fg", [{ fg: "12-24" }]), "12-24");
  assert.equal(fmtColumn(null, "avg", rows), "–");
});
