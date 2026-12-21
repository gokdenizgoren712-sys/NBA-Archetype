// Sözlük birleştirici. Her alanın EN ve TR dosyası çifttir (tests/i18n-parity.test.mjs
// anahtar kümelerinin aynı olmasını ve hiçbir değerin boş kalmamasını denetler).
// Yeni alan: <alan>.en.js + <alan>.tr.js yaz, buraya iki satır ekle, PAIRS'e ekle.
import { en as legacyEn } from "./en.js";
import { tr as legacyTr } from "./tr.js";
import { shellEn } from "./shell.en.js";
import { shellTr } from "./shell.tr.js";
import { homeEn } from "./home.en.js";
import { homeTr } from "./home.tr.js";
import { accountEn } from "./account.en.js";
import { accountTr } from "./account.tr.js";
import { playersEn } from "./players.en.js";
import { playersTr } from "./players.tr.js";
import { archetypeEn } from "./archetype.en.js";
import { archetypeTr } from "./archetype.tr.js";
import { pages3bEn } from "./pages3b.en.js";
import { pages3bTr } from "./pages3b.tr.js";
import { fantasyEn } from "./fantasy.en.js";
import { fantasyTr } from "./fantasy.tr.js";
import { gamesEn } from "./games.en.js";
import { gamesTr } from "./games.tr.js";
import { legalEn } from "./legal.en.js";
import { legalTr } from "./legal.tr.js";
import { errorsEn } from "./errors.en.js";
import { errorsTr } from "./errors.tr.js";
import { historyEn } from "./history.en.js";
import { historyTr } from "./history.tr.js";
import { labEn } from "./lab.en.js";
import { labTr } from "./lab.tr.js";

// Parity testi bu listeyi okur.
export const PAIRS = {
  legacy: [legacyEn, legacyTr],
  shell: [shellEn, shellTr],
  home: [homeEn, homeTr],
  account: [accountEn, accountTr],
  players: [playersEn, playersTr],
  archetype: [archetypeEn, archetypeTr],
  pages3b: [pages3bEn, pages3bTr],
  fantasy: [fantasyEn, fantasyTr],
  games: [gamesEn, gamesTr],
  legal: [legalEn, legalTr],
  errors: [errorsEn, errorsTr],
  history: [historyEn, historyTr],
  lab: [labEn, labTr],
};

export const DICTS = {
  en: { ...legacyEn, ...shellEn, ...homeEn, ...accountEn, ...playersEn, ...archetypeEn, ...pages3bEn, ...fantasyEn, ...gamesEn, ...legalEn, ...errorsEn, ...historyEn, ...labEn },
  tr: { ...legacyTr, ...shellTr, ...homeTr, ...accountTr, ...playersTr, ...archetypeTr, ...pages3bTr, ...fantasyTr, ...gamesTr, ...legalTr, ...errorsTr, ...historyTr, ...labTr },
};
