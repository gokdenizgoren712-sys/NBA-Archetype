import test from "node:test";
import assert from "node:assert/strict";
import { moveLabel, KINDS } from "../src/lib/predictions.js";

test("moveLabel: yükseliş/düşüş/yeni/sabit", () => {
  assert.deepEqual(moveLabel({ move: 2 }), { text: "▲ 2", tone: "up" });
  assert.deepEqual(moveLabel({ move: -3 }), { text: "▼ 3", tone: "down" });
  assert.equal(moveLabel({ is_new: true, move: null }).tone, "new");
  assert.equal(moveLabel({ move: 0 }).tone, "flat");
  assert.equal(moveLabel({ move: null }).tone, "flat");
});
test("KINDS dört sekme", () => assert.deepEqual(KINDS.map((k) => k[0]), ["mvp", "all-star", "all-nba", "awards"]));

import { emptyPayload, placeAt, clearSlot, canPlace, firstEmpty, filled, filterPool, shareUrl, LISTS } from "../src/lib/predictions.js";

test("emptyPayload boyutları", () => {
  assert.equal(emptyPayload("mvp").top.length, 10);
  assert.deepEqual(Object.values(emptyPayload("all-nba")).map((r) => r.length), [5, 5, 5]);
  assert.deepEqual(Object.values(emptyPayload("all-star")).map((r) => r.length), [12, 12]);
  assert.deepEqual(Object.keys(LISTS), ["mvp", "all-star", "all-nba"]);
});
test("placeAt: boş slota koy, başka slottan taşı, dolu slotla yer değiştir — aynı oyuncu iki yerde olmaz", () => {
  let p = emptyPayload("mvp");
  p = placeAt(p, "top", 0, "A"); p = placeAt(p, "top", 1, "B");
  assert.deepEqual(p.top.slice(0, 3), ["A", "B", null]);
  p = placeAt(p, "top", 1, "A");                                   // A'yı B'nin yerine: yer değiştir
  assert.deepEqual(p.top.slice(0, 2), ["B", "A"]);
  p = placeAt(p, "top", 5, "A");                                   // boş slota taşı: eski yer B kalır, A eski yerinden gider
  assert.equal(p.top.filter((x) => x === "A").length, 1);
  assert.equal(p.top[5], "A");
  const same = placeAt(p, "top", 5, "A");
  assert.deepEqual(same, p);                                       // kendi slotuna bırakma değişmez
});
test("placeAt saf; clearSlot; filled", () => {
  const p = placeAt(emptyPayload("mvp"), "top", 0, "A");
  const q = clearSlot(p, "top", 0);
  assert.equal(p.top[0], "A"); assert.equal(q.top[0], null);
  assert.equal(filled(p), 1); assert.equal(filled(q), 0);
});
test("All-Star konferans kuralı + firstEmpty", () => {
  const e = { name: "E1", conf: "East" };
  assert.ok(canPlace("all-star", "East", e)); assert.ok(!canPlace("all-star", "West", e)); assert.ok(canPlace("mvp", "top", e));
  const p = emptyPayload("all-star");
  assert.deepEqual(firstEmpty("all-star", p, e), ["East", 0]);
  assert.deepEqual(firstEmpty("all-star", p, { conf: "West" }), ["West", 0]);
  const full = { East: Array(12).fill("x"), West: Array(12).fill(null) };
  assert.equal(firstEmpty("all-star", full, e), null);
});
test("filterPool: aksan/harf duyarsız metin + pozisyon + arketip + takım", () => {
  const pl = [{ name: "Nikola Jokić", pos: "C", arch: "Hub", team: "DEN" }, { name: "Luka Dončić", pos: "PG", arch: "Engine", team: "LAL" }];
  assert.equal(filterPool(pl, { q: "jokic" }).length, 1);
  assert.equal(filterPool(pl, { q: "DONCIC" })[0].team, "LAL");
  assert.equal(filterPool(pl, { pos: "C" }).length, 1);
  assert.equal(filterPool(pl, { arch: "Engine", team: "LAL" }).length, 1);
  assert.equal(filterPool(pl, { arch: "Engine", team: "DEN" }).length, 0);
  assert.equal(filterPool(pl).length, 2);
});
test("shareUrl", () => assert.equal(shareUrl("https://x.io", 7, "mvp"), "https://x.io/basketball/game/predictions/list/7/mvp"));

import { NAV, isActive } from "../src/components/shell/nav.js";
import { readFileSync as rf } from "node:fs";

test("Games menüsü: her oyun sayfasında TEK öğe aktif (Lineup Builder kardeş oyunlarda kapalı)", () => {
  const items = NAV.games.flatMap((g) => g.items);
  for (const p of ["/basketball/game/predictions", "/basketball/game/predictions/mine/mvp", "/basketball/game/predictions/community/all-nba",
    "/basketball/game/chemistry", "/basketball/game/higher-lower", "/basketball/game/daily-player", "/basketball/game/deal"]) {
    const on = items.filter((i) => isActive(i, p));
    assert.equal(on.length, 1, `${p}: ${on.map((i) => i.label)}`);
  }
  assert.ok(isActive(items.find((i) => i.label === "Lineup Builder"), "/basketball/game/single"));
});
test("Games menüsü: her oyunun ayrı ikonu var; Sidebar/Drawer exclude'u isActive'e iletir", () => {
  const dailies = NAV.games.find((g) => g.title === "Daily games").items.map((i) => i.icon);
  assert.equal(new Set(dailies).size, dailies.length);
  for (const f of ["Sidebar", "MobileDrawer"]) {
    assert.match(rf(new URL(`../src/components/shell/${f}.jsx`, import.meta.url), "utf8"), /isActive\(\{ to, also, exclude \}/);
  }
});
