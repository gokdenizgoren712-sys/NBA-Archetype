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

// Parity testi bu listeyi okur.
export const PAIRS = {
  legacy: [legacyEn, legacyTr],
  shell: [shellEn, shellTr],
  home: [homeEn, homeTr],
  account: [accountEn, accountTr],
};

export const DICTS = {
  en: { ...legacyEn, ...shellEn, ...homeEn, ...accountEn },
  tr: { ...legacyTr, ...shellTr, ...homeTr, ...accountTr },
};
