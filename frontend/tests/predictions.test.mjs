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
