// Spin & Build — spor teması (futbol 2026-12'de kaldırıldı; yapı tek spor için kaldı).
// Renkler CSS'te (sport-theme.css); burada yalnız etiket farkları ve sınıf.
export const SPORT_THEMES = {
  basketball: {
    key: "basketball",
    name: "Basketball",
    className: "sport-basketball",
    accent: "#FFB11B",
    teamWord: "Team",
    yearWord: "Year",
    unit: "player",
    draftSize: 9,              // 5 ilk beş + 4 yedek
    starters: 5,
    bench: 4,
    simGames: 82,
    lineupWord: "Lineup",
    coachWord: "Coach",
    rooms: { seriesWord: "Series", legWord: "Game" },
  },
};

export function sportTheme(sport) {
  return SPORT_THEMES[sport] || SPORT_THEMES.basketball;
}

// Sarmalayıcı sınıfı: <div className={gameClass("basketball")}>…</div>
export function gameClass(sport, extra = "") {
  return `sb-game ${sportTheme(sport).className}${extra ? " " + extra : ""}`;
}
