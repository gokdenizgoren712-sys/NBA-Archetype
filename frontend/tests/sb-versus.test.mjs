/* Spin & Build — Faz 4: Same Screen ortak kareleri (docs/GAME_UI_REBUILD_PLAN.md). Mockup 7a–7i, 8a–8h. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

test("Same Screen basketbol: sayfa yalnız yeni sahneleri çiziyor, mantık yerinde", () => {
  const p = src("pages", "SameScreenGame.jsx");
  for (const c of ["BasketballVersusDraft", "BasketballVersusLocked", "BasketballVersusHire", "BasketballVersusMatchup", "BasketballVersusSeries", "BasketballVersusFinal"]) {
    assert.match(p, new RegExp(`<${c}`), c);
  }
  assert.match(p, /<EraStep sport="basketball"/);
  assert.match(p, /<SetupHub /);
  // oyun kuralları dokunulmadan: karşı-joker, ban, snake sırası, best-of-7
  assert.match(p, /useCounterJoker/);
  assert.match(p, /seriesW\[1\] >= 4 \|\| seriesW\[2\] >= 4/);
  assert.doesNotMatch(p, /PlayerSeatPanel|SeatRoster|FullCourtBoard/);
});

test("draft: karşı-joker şeridi gerçek karşı-jokerleri (BAN / Force Team / Force Year) bağlıyor", () => {
  const a = src("game", "ui", "VersusBasketball.jsx");
  assert.match(a, /counter\.onUse\("ban"\)/);
  assert.match(a, /counter\.onUse\("forceTeam"\)/);
  assert.match(a, /counter\.onUse\("forceYear"\)/);
  assert.match(src("i18n", "games.en.js"), /Use a joker on the shared spin before you pick\./);
});

test("seri: 7 maç çipi, seçilen maçın box score'u, 4 galibiyette 'See result'", () => {
  const a = src("game", "ui", "VersusBasketball.jsx");
  assert.match(a, /Array\.from\(\{ length: 7 \}/);
  assert.match(a, /label: t\("gm\.vs\.see_result"\)/);
  assert.match(src("i18n", "games.en.js"), /"gm\.vs\.see_result": "See result"/);
  assert.match(src("i18n", "games.en.js"), /Box score/);
});

test("iki taraf rengi tek yerde (versus.css), kapsam sport-theme sarmalayıcısında", () => {
  // Marka rehberi 2.0: sen = fuşya (--you-text), rakip = turkuaz (--opp); tanım sport-theme.css'te, versus/room onu kullanır
  const theme = src("game", "ui", "sport-theme.css");
  assert.match(theme, /--seat-1: +var\(--you-text\)/);
  assert.match(theme, /--seat-2: +var\(--opp\)/);
  assert.doesNotMatch(src("game", "ui", "versus.css"), /--seat-[12]: #/);
  assert.match(src("game", "ui", "VersusUi.jsx"), /<GameStage sport=\{sport\} className=\{`sb-vs/);
});

test("With a Friend (basketbol): oda ekranları RoomUi'den, oyun ekranları Versus bileşenlerinden; sunucu mesajları aynı", () => {
  const p = src("pages", "WithAFriendGame.jsx");
  for (const c of ["RoomEntry", "RoomGate", "RoomShare", "RoomSetup", "RoomNotice", "BasketballVersusDraft", "BasketballVersusLocked", "BasketballVersusHire", "BasketballVersusMatchup", "BasketballVersusSeries", "BasketballVersusFinal"]) {
    assert.match(p, new RegExp(`<${c}`), c);
  }
  for (const m of ["pick_era", "pick_player", "place_pos", "use_joker", "use_counter_joker", "confirm_ban", "dismiss_counter", "rearrange_slot", "ready_for_coaches", "pick_coach", "advance_series"]) {
    assert.match(p, new RegExp(`type: "${m}"`), m);
  }
  assert.doesNotMatch(p, /SeatPanel|FullCourtBoard|RoomLobby/);
});

test("Online (basketbol): Board ve Live yeni bileşenlerde, ağ mantığı yerinde", () => {
  const p = src("pages", "OnlineGame.jsx");
  assert.match(p, /<OnlineBoard /);
  assert.match(p, /<OnlineLive /);
  assert.match(p, /\/api\/game\/challenge/);
  assert.match(p, /\/ws\/game\/matchmaking/);
  assert.match(p, /board\/at-score/);
  assert.doesNotMatch(p, /FullCourtBoard|RoomLobby|QueuePanel/);
});

test("Faz 7: kural penceresi erişilebilir (odak, Tab döngüsü, Esc), basketbol ModeAboutModal kullanıyor", () => {
  const r = src("game", "RulesSheet.jsx");
  assert.match(r, /role="dialog" aria-modal="true"/);
  assert.match(r, /e\.key === "Escape"/);
  assert.match(r, /e\.key !== "Tab"/);
  assert.match(r, /prev\?\.focus/);
  assert.match(src("game", "ModeAboutModal.jsx"), /sport="basketball"/);
  assert.match(src("game", "ui", "rules.css"), /max-width: 700px/);
});

test("Faz 7: hata durumu boş durumdan ayrı (liderlik), hareket azaltma sonsuz animasyonları durduruyor", () => {
  assert.match(src("game", "ui", "LeaderboardCard.jsx"), /role="alert"/);
  assert.match(src("i18n", "games.en.js"), /Could not load the leaderboard/);
  assert.match(src("game", "ui", "versus.css"), /prefers-reduced-motion: reduce[\s\S]*animation: none/);
  assert.match(src("game", "ui", "sport-theme.css"), /--sb-faint: +#80808a/);
});
