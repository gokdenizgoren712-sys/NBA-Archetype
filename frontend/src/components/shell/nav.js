import { FRANCHISE_ENABLED } from "../../constants/features.js";
// Kabuk navigasyonu — iki bölüm: Basketball Analysis (scout/öğren) ve Games
// (oyunlar + fantezi). Futbol 2026-12'de siteden kaldırıldı; eski spor anahtarı
// artık bu iki bölüm arasında geçiş yapıyor. Bölüm-nötr sayfalarda (blog,
// profil, admin, yasal) son girilen bölümün menüsü gösterilir.

export const SECTION_ACCENT = { analysis: "#FFB11B", games: "#FFB11B" };
export const SECTION_HOME = { analysis: "/basketball/players", games: "/basketball/game" };
export const SECTION_LABEL = { analysis: "Basketball Analysis", games: "Games" };

export const NAV = {
  analysis: [
    { title: "Scout", items: [
      { to: "/basketball/players",    icon: "nba",        label: "NBA" },
      { to: "/basketball/gleague",    icon: "gleague",    label: "G League",   dot: "var(--lg-gleague)" },
      { to: "/basketball/ncaa",       icon: "ncaa",       label: "NCAA",       dot: "var(--lg-ncaa)" },
      { to: "/basketball/euroleague", icon: "euroleague", label: "EuroLeague", dot: "var(--lg-euroleague)" },
    ] },
    { title: "Analyze", items: [
      { to: "/basketball/explore",  icon: "explore", label: "Explore",
        also: ["/basketball/compare", "/basketball/affinity"] },
      { to: "/basketball/lineups",  icon: "lineups", label: "Lineups" },
      { to: "/basketball/history/elo", icon: "trophy", label: "History",
        also: ["/basketball/history"] },
      { to: "/basketball/lab/lineups", icon: "flask", label: "Lab",
        also: ["/basketball/lab"] },
    ] },
    { title: "Learn", items: [
      { to: "/blog",                icon: "blog",    label: "Blog" },
      { to: "/basketball/glossary", icon: "about",   label: "About",
        also: ["/basketball/about", "/basketball/methodology"] },
    ] },
  ],
  games: [
    { title: "Play", items: [
      { to: "/basketball/game",    icon: "game",    label: "Lineup Builder",
        exclude: ["/basketball/game/higher-lower", "/basketball/game/chemistry", "/basketball/game/daily-player", "/basketball/game/deal", "/basketball/game/duel", "/basketball/game/franchise", "/basketball/game/predictions", "/basketball/game/predictions/mine", "/basketball/game/predictions/community", "/basketball/game/cap-space"] },
      { to: "/basketball/game/duel", icon: "duel", label: "Card Duel" },
      ...(FRANCHISE_ENABLED ? [{ to: "/basketball/game/franchise", icon: "franchise", label: "Franchise" }] : []),
      { to: "/leaderboard",        icon: "trophy",  label: "Leaderboard" },
    ] },
    { title: "Daily games", items: [
      { to: "/basketball/game/higher-lower", icon: "hilo", label: "Higher / Lower" },
      { to: "/basketball/game/chemistry", icon: "chem", label: "Chemistry Puzzle" },
      { to: "/basketball/game/daily-player", icon: "dplayer", label: "Daily Player" },
      { to: "/basketball/game/deal", icon: "deal", label: "Deal or Dunk" },
      { to: "/basketball/game/cap-space", icon: "capspace", label: "Cap Space" },
    ] },
    { title: "Predictions", items: [
      { to: "/basketball/game/predictions", icon: "podium", label: "Predictions",
        exclude: ["/basketball/game/predictions/guess"] },
      { to: "/basketball/game/predictions/guess", icon: "guess", label: "Season picks" },
    ] },
    { title: "Fantasy", items: [
      // Fantezi: etkinken alt sayfaları açılır (tasarım L1-1).
      { to: "/basketball/fantasy", icon: "fantasy", label: "Fantasy Basketball", kids: [
        { to: "/basketball/fantasy",             label: "Home", exact: true },
        { to: "/basketball/fantasy/rankings",    label: "Rankings", also: ["/basketball/fantasy/player"] },
        { to: "/basketball/fantasy/adp",         label: "ADP vs actual" },
        { to: "/basketball/fantasy/draft-plan",  label: "Draft plan" },
        { to: "/basketball/fantasy/mock",        label: "Mock draft" },
        { to: "/basketball/fantasy/assistant",   label: "Assistant" },
        { to: "/basketball/fantasy/league-assistant", label: "League assistant" },
        { to: "/basketball/fantasy/simulator",   label: "Simulator" },
        { to: "/basketball/fantasy/week",        label: "This week" },
        { to: "/basketball/fantasy/trade",       label: "Trade" },
        { to: "/basketball/fantasy/schedule",    label: "Schedule" },
        { to: "/basketball/fantasy/methodology", label: "Methodology" },
      ] },
    ] },
  ],
};

export function cleanPath(pathname) {
  return pathname.replace(/\/+$/, "") || "/";
}

export function sportOf(pathname) {
  if (pathname === "/basketball" || pathname.startsWith("/basketball/")) return "basketball";
  return null;
}

const GAMES_PREFIXES = ["/basketball/game", "/basketball/guess", "/basketball/fantasy", "/leaderboard"];

/** Sayfa hangi bölüme ait: "games" | "analysis" | null (bölüm-nötr). */
export function sectionOf(pathname) {
  const p = cleanPath(pathname);
  if (GAMES_PREFIXES.some((g) => p === g || p.startsWith(g + "/"))) return "games";
  if (sportOf(p)) return "analysis";
  return null;
}

/* RankIt kendi rayını ve başlığını taşıyor; içindeyken site kabuğu çekilir.
   /rankit/download ve /rankit/mobile-auth sıradan sayfalar, /rankit/app
   telefon prototipi — onlar kapsam dışı. */
const RANKIT_PLAIN_PAGES = ["/rankit/app", "/rankit/download", "/rankit/mobile-auth", "/rankit/_preview"];

export function isRankItWeb(pathname) {
  const path = cleanPath(pathname);
  if (path !== "/rankit" && !path.startsWith("/rankit/")) return false;
  return !RANKIT_PLAIN_PAGES.some((page) => path === page || path.startsWith(`${page}/`));
}

export function isRankItApp(pathname) {
  return isRankItWeb(pathname) || cleanPath(pathname) === "/rankit/app";
}

/** Kabuğun hiç görünmediği rotalar: RankIt'in kendi uygulaması. */
/** Giriş/kayıt/şifre ekranları — ortalı form, kenar çubuğu ve üst bar yok (10c/17d). */
export function isAuthRoute(pathname) {
  return /^\/(login|register|forgot-password|reset-password|rankit\/download|rankit\/mobile-auth|app-auth|confirm-email)$/.test(cleanPath(pathname));
}

export function shellHidden(pathname) {
  return isRankItApp(pathname);
}

/** Oyun ekranı mı (mod seçimi değil, oynanan ekran) — dar ekranda kenar
    çubuğu bunlarda kapalı başlar: mock'lar 1440 genişlikte ve açık çubuk
    1280'de draft kortunu 568px'ten 408px'e indiriyor. */
export function isPlayRoute(pathname) {
  return /^\/basketball\/game\/.+/.test(cleanPath(pathname));
}

export function isActive(item, pathname) {
  const p = cleanPath(pathname);
  if ((item.exclude || []).some((x) => p === x || p.startsWith(x + "/"))) return false;
  if (item.exact) return p === item.to;
  return p === item.to || p.startsWith(item.to + "/")
    || (item.also || []).some((a) => p === a || p.startsWith(a + "/"));
}

/* ── Breadcrumb ─────────────────────────────────────────────────────
   Masaüstünde sayfanın ilk satırı, mobilde üst barın başlığı (son parça). */
export const CRUMBS = [
  [/^\/basketball\/guess(\/.+)?$/,      ["Predictions", "Season picks"]],
  [/^\/basketball\/game\/predictions\/guess(\/.+)?$/, ["Predictions", "Season picks"]],
  [/^\/basketball\/game$/,            ["Lineup Builder"]],
  [/^\/basketball\/game\/higher-lower$/, ["Daily games", "Higher / Lower"]],
  [/^\/basketball\/game\/chemistry$/, ["Daily games", "Chemistry Puzzle"]],
  [/^\/basketball\/game\/daily-player$/, ["Daily games", "Daily Player"]],
  [/^\/basketball\/game\/deal$/, ["Daily games", "Deal or Dunk"]],
  [/^\/basketball\/game\/duel$/, ["Play", "Card Duel"]],
  [/^\/basketball\/game\/franchise$/, ["Play", "Franchise"]],
  [/^\/basketball\/game\/cap-space$/, ["Daily games", "Cap Space"]],
  [/^\/basketball\/game\/predictions$/, ["Predictions"]],
  [/^\/basketball\/game\/predictions\/mine/, ["Predictions", "My lists"]],
  [/^\/basketball\/game\/predictions\/community/, ["Predictions", "Community"]],
  [/^\/basketball\/game\/predictions\/list/, ["Predictions", "Shared list"]],
  [/^\/basketball\/game\/single$/,    ["Lineup Builder", "Single player"]],
  [/^\/basketball\/game\/same-screen$/, ["Lineup Builder", "Same Screen"]],
  [/^\/basketball\/game\/friend$/,    ["Lineup Builder", "With a Friend"]],
  [/^\/basketball\/game\/online$/,    ["Lineup Builder", "Online"]],
  [/^\/basketball\/methodology$/,     ["About", "Methodology"]],
  [/^\/leaderboard$/,                  ["Leaderboard"]],
  [/^\/basketball\/players$/,         ["NBA players"]],
  [/^\/basketball\/players\/(.+)$/,   (m) => ["NBA players", decodeURIComponent(m[1])]],
  [/^\/basketball\/lineups$/,         ["Lineups"]],
  [/^\/basketball\/explore$/,         ["Explore", "Map"]],
  [/^\/basketball\/compare$/,         ["Explore", "Compare"]],
  [/^\/basketball\/affinity$/,        ["Explore", "Affinity"]],
  [/^\/basketball\/history\/elo$/,        ["History", "Elo"]],
  [/^\/basketball\/history\/scorigami$/,  ["History", "Scorigami"]],
  [/^\/basketball\/history\/margins$/,    ["History", "Margins"]],
  [/^\/basketball\/history\/one-of-one$/, ["History", "One of One"]],
  [/^\/basketball\/history\/worth-watching$/,["History", "Worth Watching"]],
  [/^\/basketball\/history\/craziest$/,      ["History", "Craziest"]],
  [/^\/basketball\/history\/heartbreak$/,    ["History", "Heartbreak"]],
  [/^\/basketball\/history\/biggest-shots$/, ["History", "Biggest Shots"]],
  [/^\/basketball\/history\/closers$/,       ["History", "Closers"]],
  [/^\/basketball\/history\/champions$/,     ["History", "Champions Elo"]],
  [/^\/basketball\/lab\/lineups$/,           ["Lab", "Lineups"]],
  [/^\/basketball\/lab\/duos-trios$/,        ["Lab", "Duos & Trios"]],
  [/^\/basketball\/lab\/on-off$/,            ["Lab", "On-Off"]],
  [/^\/basketball\/lab\/closing-lineups$/,   ["Lab", "Closing Lineups"]],
  [/^\/basketball\/lab\/archetype-fit$/,     ["Lab", "Archetype Fit"]],
  [/^\/basketball\/history\/rivalries$/,     ["History", "Rivalries"]],
  [/^\/basketball\/history\/milestones$/,    ["History", "Milestones"]],
  [/^\/basketball\/history\/revenge$/,       ["History", "Revenge"]],
  [/^\/basketball\/lab\/assist-network$/,    ["Lab", "Assist Network"]],
  [/^\/basketball\/lab\/signature-moves$/,   ["Lab", "Signature Moves"]],
  [/^\/basketball\/lab\/shot-map$/,          ["Lab", "Shot Map"]],
  [/^\/basketball\/lab\/nemesis$/,           ["Lab", "Nemesis"]],
  [/^\/basketball\/history\/holidays$/,      ["History", "Holidays"]],
  [/^\/basketball\/history\/time-machine$/,  ["History", "Time Machine"]],
  [/^\/basketball\/lab\/free-throws$/,       ["Lab", "Free Throws"]],
  [/^\/basketball\/lab\/shot-quality$/,      ["Lab", "Shot Quality"]],
  [/^\/basketball\/lab\/rapm$/,              ["Lab", "RAPM"]],
  [/^\/basketball\/glossary$/,        ["About", "Glossary"]],
  [/^\/basketball\/about$/,           ["About", "Methodology"]],
  [/^\/basketball\/fantasy$/,             ["Fantasy"]],
  [/^\/basketball\/fantasy\/rankings$/,    ["Fantasy", "Rankings"]],
  [/^\/basketball\/fantasy\/player\/.+$/,  ["Fantasy", "Rankings", "Player"]],
  [/^\/basketball\/fantasy\/adp$/,         ["Fantasy", "ADP vs actual"]],
  [/^\/basketball\/fantasy\/draft-plan$/,  ["Fantasy", "Draft plan"]],
  [/^\/basketball\/fantasy\/mock$/,        ["Fantasy", "Mock draft"]],
  [/^\/basketball\/fantasy\/assistant$/,   ["Fantasy", "Draft assistant"]],
  [/^\/basketball\/fantasy\/league-assistant$/, ["Fantasy", "League assistant"]],
  [/^\/basketball\/fantasy\/schedule$/,    ["Fantasy", "Schedule"]],
  [/^\/basketball\/fantasy\/simulator$/,   ["Fantasy", "Season simulator"]],
  [/^\/basketball\/fantasy\/week$/,        ["Fantasy", "This week"]],
  [/^\/basketball\/fantasy\/trade$/,       ["Fantasy", "Trade analyzer"]],
  [/^\/basketball\/fantasy\/saved$/,       ["Fantasy", "My leagues and drafts"]],
  [/^\/basketball\/fantasy\/methodology$/, ["Fantasy", "Methodology"]],
  [/^\/basketball\/gleague$/,         ["G League"]],
  [/^\/basketball\/ncaa$/,            ["NCAA"]],
  [/^\/basketball\/euroleague$/,      ["EuroLeague"]],
  [/^\/blog$/,                        ["Blog"]],
  [/^\/blog\/.+$/,                    ["Blog", "Article"]],
  [/^\/profile$/,                     ["Account", "Profile"]],
  [/^\/settings$/,                    ["Settings"]],
  [/^\/account\/delete$/,              ["Settings", "Delete account"]],
  [/^\/login$/,                       ["Sign in"]],
  [/^\/register$/,                    ["Create account"]],
  [/^\/forgot-password$/,             ["Reset password"]],
  [/^\/reset-password$/,              ["Reset password"]],
  [/^\/admin\/?(.*)$/,                (m) => ["Admin", ...(m[1] ? [m[1].split("/")[0].replace(/-/g, " ").replace(/^\w/, c => c.toUpperCase())] : [])]],
  [/^\/privacy-policy$/,              ["Privacy"]],
  [/^\/terms-of-service$/,            ["Terms"]],
  [/^\/community-guidelines$/,        ["Community guidelines"]],
  [/^\/contact$/,                     ["Contact"]],
  [/^\/affiliate-disclosure$/,        ["Affiliate disclosure"]],
  [/^\/rankit\/download$/,            ["RankIt", "Download"]],
];

export function crumbsFor(pathname) {
  const p = cleanPath(pathname);
  const section = sectionOf(p);
  const head = section ? [{ label: SECTION_LABEL[section], to: SECTION_HOME[section] }] : [];
  for (const [re, val] of CRUMBS) {
    const m = p.match(re);
    if (m) {
      const parts = typeof val === "function" ? val(m) : val;
      return [...head, ...parts.map(label => ({ label }))];
    }
  }
  return head;
}
