import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { votablePlayers, playersHint, potmNudge } from "../src/rankit/redesign/playedPlayers.js";
import { updateAvailable, checkForUpdate } from "../src/rankit/updateCheck.js";

const read = (p) => readFileSync(new URL(`../src/rankit/${p}`, import.meta.url), "utf8");

// Her iki players_state için seçicinin ne yaptığı (web ve telefon aynı helper'ı kullanır).
const nba = { status: "finished", lineups: [], players_state: "roster", players: [{ id: 5, name: "Tracy McGrady", team: "HOU", team_id: 1 }] };
const football = { status: "finished", players_state: "lineup",
  lineups: [{ team: "ARS", team_id: 1, side: "home", starters: [{ player_id: 9, name: "Saka", played: true }], bench: [] }], players: [] };
const empty = { status: "finished", lineups: [], players_state: "none", players: [] };

test("roster (NBA) ve lineup (futbol) durumunda seçici oyuncu listeler, none'da sebep söyler", () => {
  assert.deepEqual(votablePlayers(nba).map((p) => p.id), [5]);
  assert.deepEqual(votablePlayers(football).map((p) => p.id), [9]);   // 16531: players boş, lineup dolu
  assert.deepEqual(votablePlayers(empty), []);
  assert.match(playersHint(empty), /No players are listed/);
});

test("web Inspector ve telefon (RankItPrototype) AYNI helper'ı kullanır; yalnız lineups'a bakan eski çağrı yok", () => {
  const web = read("web/Inspector.jsx"), phone = read("RankItPrototype.jsx");
  for (const src of [web, phone]) {
    assert.match(src, /votablePlayers\(/);
    assert.match(src, /playersHint\(/);
    assert.doesNotMatch(src, /playedPlayers\((detail\?\.|match\.)lineups/);
  }
  assert.match(web, /<PlayersBlock /);
});

test("PlayersBlock: seçici yoksa boş ekran yerine ipucu yazılır", () => {
  const src = read("web/PlayersBlock.jsx");
  assert.match(src, /if \(!playerOptions\?\.length\) return <p className="riw-insp-fine">\{hint\}<\/p>/);
  assert.match(src, /CHOOSE/);
});

test("puan sonrası sonuç ekranları POTM'a yol gösterir (QuickRate oyuncu sormuyor)", () => {
  assert.equal(potmNudge({ potmId: null }), "Player of the match and respect are under Edit.");
  assert.equal(potmNudge({ potmId: 7 }), "");
  assert.match(read("web/CollectibleOverlay.jsx"), /potmNudge\(entry\)/);
  assert.match(read("redesign/CollectibleResult.jsx"), /potmNudge\(entry\)/);
});

test("yeni APK denetimi: yalnız daha yüksek versionCode'da, kapatılmış sürümde susar", async () => {
  const rel = { version_name: "0.7.2-alpha", version_code: 15 };
  assert.deepEqual(updateAvailable("14", rel), { versionName: "0.7.2-alpha", versionCode: 15 });
  assert.equal(updateAvailable("15", rel), null);
  assert.equal(updateAvailable("abc", rel), null);                       // okunamıyorsa yanlış alarm yok
  assert.equal(updateAvailable("14", null), null);
  const run = (dismissed) => checkForUpdate({ getInfo: async () => ({ build: "14" }), fetchLatest: async () => rel, dismissed });
  assert.equal((await run(0)).versionCode, 15);
  assert.equal(await run("15"), null);
  assert.equal(await checkForUpdate({ getInfo: async () => { throw new Error("web"); }, fetchLatest: async () => rel }), null);
});

test("mobil uygulama güncelleme bandını yalnız sideload kanalında kurar; sürüm kodu 14'ten yüksek", () => {
  const app = read("RankItMobileApp.jsx");
  assert.match(app, /if \(IS_STORE_BUILD\) return undefined/);
  assert.match(app, /ri-update-banner/);
  const gradle = readFileSync(new URL("../android/app/build.gradle", import.meta.url), "utf8");
  assert.ok(Number(gradle.match(/versionCode (\d+)/)[1]) >= 15);
});

import { PICKER_ROLES } from "../src/rankit/redesign/playedPlayers.js";

test("KÖK NEDEN: seçici, votablePlayers'ın ürettiği her rolü listeler (ROSTER eksikken liste boş görünüyordu)", () => {
  for (const match of [nba, football]) {
    for (const player of votablePlayers(match)) assert.ok(PICKER_ROLES.includes(player.role), `rol ${player.role} seçicide yok`);
  }
  const picker = read("redesign/PlayersPicker.jsx");
  assert.match(picker, /PICKER_ROLES\.map\(/);
  assert.doesNotMatch(picker, /\["STARTED", "CAME ON"\]\.map/);
});

// Canlı /matches/{id} yanıtları (kısaltılmış, 2026-12-07): 437420 NBA roster, 937509 T-Mac roster,
// 6106 futbol lineup (+sezon kadrosu), 16531 futbol lineup (players boş).
for (const [id, state, min] of [[437420, "roster", 30], [937509, "roster", 20], [6106, "lineup", 20], [16531, "lineup", 20]]) {
  test(`canlı yanıt ${id} (${state}): votablePlayers boş dönmez, seçici her oyuncuyu listeler`, () => {
    const match = JSON.parse(readFileSync(new URL(`./fixtures/live-match-${id}.json`, import.meta.url), "utf8"));
    assert.equal(match.players_state, state);
    const rows = votablePlayers(match);
    assert.ok(rows.length >= min, `${id}: ${rows.length} oyuncu`);
    for (const p of rows) {
      assert.ok(Number.isSafeInteger(p.id) && p.id > 0, "kimlik");
      assert.ok(p.name && p.team, `${id}: ad/takım eksik`);          // seçici takıma göre sekme açar
      assert.ok(PICKER_ROLES.includes(p.role), `${id}: rol ${p.role}`);
    }
    assert.ok(new Set(rows.map((p) => p.team)).size >= 2, "iki takım sekmesi");
  });
}

test("QuickRate'te oyuncu seçici yok: puan sonrası 'LOG & CHOOSE' kaydedip maç panelini açar", () => {
  const quick = read("web/QuickRate.jsx"), web = read("web/RankItWeb.jsx");
  assert.match(quick, /LOG &amp; CHOOSE/);
  assert.match(quick, /then === "players" && onOpenMatch/);
  assert.match(web, /onOpenMatch=\{\(id\) => \{ setQuick\(null\); openMatch\(id\); \}\}/);
});
