// Hangi rotaların içeriği çevrildi? Çevrilmemiş rotada <main lang="en"> verilir: içerik gerçekten
// İngilizce olduğu için tarayıcı CSS büyük harfte "i" → "I" yapar (lang="tr" iken "İ" olurdu:
// "FİLTERS"). Her faz çevirdiği rotayı buraya ekler; parity testi şablonu denetler.
export const TRANSLATED_ROUTES = [
  /^\/$/,                                                   // Home
  /^\/(login|register|forgot-password|reset-password|confirm-email|app-auth)$/,
  /^\/(settings|profile)$/,
  /^\/account\/delete$/,
  /^\/(privacy-policy|terms-of-service|community-guidelines|contact|affiliate-disclosure)$/,   // yasal sayfalar (TR gövde: pages/legal/legalTr.jsx)
  /^\/basketball\/(explore|compare|affinity|glossary|about|methodology|lineups)$/,   // 3b: araçlar ve öğrenme sayfaları
  /^\/leaderboard$/,
  /^\/basketball\/(players|players\/[^/]+|gleague|ncaa|euroleague)$/,   // Players, PlayerProfile, lig listeleri
  /^\/basketball\/fantasy(\/.*)?$/,                          // Faz 4: Fantasy (tüm alt sayfalar)
  /^\/basketball\/game\/(higher-lower|chemistry|daily-player|deal|cap-space)$/,   // Faz 5a: günlük oyunlar
  /^\/basketball\/game\/(online|duel)$/,                           // Faz 5c-2: Online Opponent
  /^\/basketball\/game\/(same-screen|single|friend)$/,         // Faz 5c-2b/3: Same Screen, Lineup Builder, With a Friend
  /^\/basketball\/history(\/(elo|scorigami|margins|one-of-one|worth-watching|craziest|heartbreak|biggest-shots|closers|champions|rivalries|milestones|revenge|holidays|time-machine))?$/,   // History (PBP F1+F2)
  /^\/basketball\/lab(\/(lineups|duos-trios|on-off|closing-lineups|archetype-fit|assist-network|signature-moves|shot-map|nemesis|free-throws|shot-quality|rapm))?$/,   // Lab (PBP F3)
  /^\/blog(\/[^/]+)?$/,                                     // Faz 6: blog arayüzü (yazı gövdesi İngilizce kalır)
  /^\/basketball\/game$/,                                   // Faz 5c-1: mod seçimi (kurallar penceresi dahil)
  /^\/basketball\/game\/predictions(\/(mine|community)(\/[^/]+)?|\/list\/[^/]+\/[^/]+|\/guess(\/[^/]+)?)?$/,   // Faz 5b: Tahminler + listeler + Guess
];

const clean = (p) => p.replace(/\/+$/, "") || "/";

/** İçerik alanının dili: çevrilmiş rotada seçili dil, değilse "en". */
export function contentLang(pathname, lang) {
  if (lang === "en") return "en";
  const p = clean(pathname);
  return TRANSLATED_ROUTES.some((re) => re.test(p)) ? lang : "en";
}
