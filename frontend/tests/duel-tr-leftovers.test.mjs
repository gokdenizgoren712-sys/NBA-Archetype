/* Card Duel / Franchise: TR değeri EN ile aynı kalan anahtarlar yalnız bilinçli listedekiler olabilir. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { PAIRS } from "../src/i18n/index.js";

// Özel ad / uluslararası terim / sayı-sembol: bilinçli aynı bırakılanlar
const WHITELIST = new Set([
  "duel_cup_final", "fr_title", "duel_log_score", "fr_draft_title", 
]);

test("duel_/fr_ anahtarlarında EN'le aynı kalan TR değeri yok (whitelist hariç)", () => {
  const left = [];
  for (const [en, tr] of Object.values(PAIRS)) {
    for (const k of Object.keys(en)) {
      if (!/^(duel_|fr_|gm\.card|gm\.rl)/.test(k)) continue;
      if (en[k] === tr[k] && !WHITELIST.has(k)) left.push(k);
    }
  }
  assert.deepEqual(left, [], "TR'ye çevrilmemiş: " + left.join(", "));
});
