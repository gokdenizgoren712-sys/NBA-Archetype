import { useState } from "react";
import { Link } from "react-router-dom";
import ExploreHeader from "../components/explore/ExploreHeader";
import AdSlot from "../components/ads/AdSlot";
import { FUNDAMENTALS_TABS } from "./Glossary";
import { CORE_COMPONENTS, MODIFIER_COMPONENTS } from "../data/glossary";
import { ARCHETYPE_COLOR } from "../constants/archetypeColors";
import { useLang } from "../contexts/LanguageContext";
import "./fundamentals.css";

// ── Fundamentals · About & method (handoff 17a) ─────────────────────────────
// Solda okunur bölümler (24px başlık + 15px paragraf, ~68ch), sağda veriden
// gelen büyük sayılar + arketip renkleri + sürüm notları. Önceki emoji ikonlu
// açılır kartlar kalktı; her bölüm doğrudan ilgili sayfaya bağlanıyor.

const CHANGELOG = [
  {
    version: "v2.21.0", date: "January 2027",
    label: "Companion apps",
    items: ["Signing in to a companion app now asks you once to confirm that you are 18 or older", "The privacy page of our companion apps now covers shared teams"],
  },
  {
    version: "v2.20.2", date: "January 2027",
    label: "Privacy",
    items: ["The privacy page of our companion apps now covers adverts and subscriptions"],
  },
  {
    version: "v2.20.1", date: "January 2027",
    label: "Fantasy",
    items: ["Season-to-date Fantasy numbers come back within minutes after a site update instead of up to an hour"],
  },
  {
    version: "v2.20.0", date: "January 2027",
    label: "One look",
    items: ["Primary Arch, the games, Fantasy and RankIt now share the same background, fonts and colors", "In games and matchups you are always pink and your opponent is always turquoise", "Trades and player comparisons use the same two colors, so the sides are easy to tell apart", "Small text is larger, and several pages fit better on phones", "Fixed: the site could briefly show the maintenance page while data was still loading"],
  },
  {
    version: "v2.19.0", date: "December 2026",
    label: "Behind the scenes",
    items: ["Groundwork for optional subscriptions in companion apps. Nothing on this site changes and nothing is on sale", "Shared links now show the Primary Arch name and address"],
  },
  {
    version: "v2.18.1", date: "December 2026",
    label: "RankIt",
    items: ["Cleaner bottom menu in RankIt: the small line above the selected tab is gone"],
  },
  {
    version: "v2.18.0", date: "December 2026",
    label: "Google sign-in",
    items: ["Connect any Google account to your Primary Arch account in Settings, even if its email is different", "See which Google address is connected, and disconnect it"],
  },
  {
    version: "v2.17.1", date: "December 2026",
    label: "Fixes",
    items: ["Removed unfinished editor notes from the privacy, terms and contact pages", "Footer links no longer get cut off on phones"],
  },
  {
    version: "v2.17.0", date: "December 2026",
    label: "Account",
    items: ["Groundwork for using your Primary Arch account in upcoming companion apps", "Your data export will include anything those apps save to your account"],
  },
  {
    version: "v2.16.1", date: "December 2026",
    label: "Players",
    items: ["Player pages fit phones and tablets better: the lineup note sits under the card and the name no longer runs into the rating"],
  },
  {
    version: "v2.16.0", date: "December 2026",
    label: "Players",
    items: ["Archetypes now come with the trait that stands out most, like \"Gravity Engine\", for NBA seasons back to 1983-84", "A second trait appears on the player page when there is one", "Trait data is limited before 2013-14, so most older players show the archetype alone"],
  },
  {
    version: "v2.15.15", date: "December 2026",
    label: "Under the hood",
    items: ["Collecting more official stats for the 1996-97 to 2012-13 seasons. Nothing changes on player pages"],
  },
  {
    version: "v2.15.14", date: "December 2026",
    label: "Under the hood",
    items: ["More background checks on past seasons. Nothing changes on player pages"],
  },
  {
    version: "v2.15.13", date: "December 2026",
    label: "Under the hood",
    items: ["Background checks on past seasons now run separately, so they don't slow the site down"],
  },
  {
    version: "v2.15.12", date: "December 2026",
    label: "Players",
    items: ["The defense score now also appears on the player page, next to the summary"],
  },
  {
    version: "v2.15.11", date: "December 2026",
    label: "Players",
    items: [
      "New defense score on NBA player cards: a 0-100 percentile among this season's players, kept separate from the overall rating",
      "Player positions for 2026-27 are more accurate, which also corrects the archetype of some players",
      "Fixed lineup suggestions and the role impact chart staying empty early in the season",
    ],
  },
  {
    version: "v2.15.10", date: "December 2026",
    label: "Data",
    items: ["The daily season update now records where player positions came from, so gaps in the source data are easier to spot"],
  },
  {
    version: "v2.15.9", date: "December 2026",
    label: "Data",
    items: [
      "Stephen Curry has the Gravity trait for 2025-26, marked as our estimate because NBA.com doesn't list a value for him",
      "Player cards from past NBA seasons now show the player's active traits",
    ],
  },
  {
    version: "v2.15.8", date: "December 2026",
    label: "Data",
    items: ["Adjusted plus-minus (RAPM) for 2003-04 to 2006-07 is being recalculated with about 2,400 more games"],
  },
  {
    version: "v2.15.7", date: "December 2026",
    label: "Fix",
    items: ["The games note on the RAPM page now shows the exact number of games used"],
  },
  {
    version: "v2.15.6", date: "December 2026",
    label: "Fix",
    items: [
      "RAPM leaders are numbered without gaps, and seasons with missing games say how many games were used",
      "The bottom bar takes up far less of the screen on phones",
    ],
  },
  {
    version: "v2.15.5", date: "December 2026",
    label: "Data",
    items: ["The server now tracks how many games from each season feed the adjusted plus-minus ratings"],
  },
  {
    version: "v2.15.4", date: "December 2026",
    label: "Fix",
    items: ["Background processing of play-by-play history no longer waits half an hour when another data job is running"],
  },
  {
    version: "v2.15.3", date: "December 2026",
    label: "Data",
    items: ["Official Gravity values are now kept on record even if a player later drops off the league list"],
  },
  {
    version: "v2.15.2", date: "December 2026",
    label: "Data",
    items: ["The server now checks which past seasons have official Gravity data, a first step for players missing it"],
  },
  {
    version: "v2.15.1", date: "December 2026",
    label: "Fixes",
    items: ["RAPM seasons now save their progress while they are being computed"],
  },
  {
    version: "v2.15.0", date: "December 2026",
    label: "Shot quality",
    items: [
      "New in Lab: Shot Quality shows who scores more than their shots are worth, and who takes the hardest ones, with the margin of error next to every number",
      "Shot Map can now be colored by points above or below expected",
      "New in Lab: RAPM, player impact on offense and defense with teammates and opponents adjusted out. Seasons fill in as they finish computing",
      "Player cards now flag ratings that are based on limited minutes",
    ],
  },
  {
    version: "v2.14.0", date: "December 2026",
    label: "Impact data",
    items: [
      "New data behind the scenes: player impact ratings split into offense and defense, and shot quality based on where and how each shot was taken",
      "Pages for both are coming next",
    ],
  },
  {
    version: "v2.13.1", date: "December 2026",
    label: "Fix",
    items: [
      "Free Throws and Time Machine rosters now load after data updates",
    ],
  },
  {
    version: "v2.13.0", date: "December 2026",
    label: "History & Lab",
    items: [
      "History gets Worth Watching, Craziest, Heartbreak, Biggest Shots, Closers, Champions Elo, Rivalries, Milestones, Revenge, Holidays and Time Machine",
      "New Lab section under Analyze: lineups, duos and trios, on-off, closing lineups, archetype fit, assist networks, signature moves, shot maps, nemesis and free throws",
      "Season pickers now only list seasons that have data",
    ],
  },
  {
    version: "v2.12.0", date: "December 2026",
    label: "History data",
    items: [
      "New data behind History: rivalries, milestone watch, revenge games, assist networks, signature moves and shot maps",
      "Worth Watching scores now separate the very best games instead of bunching at the top",
    ],
  },
  {
    version: "v2.11.0", date: "December 2026",
    label: "History",
    items: [
      "New History section: franchise Elo ratings since 1946, Scorigami, game margins and one-of-one stat lines",
      "Card Duel and Franchise error messages now appear in your language",
    ],
  },
  {
    version: "v2.10.0", date: "December 2026",
    label: "History data",
    items: [
      "Behind the scenes: every NBA game since 1946 now feeds team Elo ratings, Scorigami and one-of-one stat lines. Pages are coming next",
    ],
  },
  {
    version: "v2.9.3", date: "December 2026",
    label: "Franchise",
    items: [
      "New game mode: Franchise. Build a team over a 10-season campaign with jokers, trades, draft picks and playoff runs",
      "Daily run, era and $20 front-office modes, a same-seed race against a friend, and a 2–4 player shared draft league",
    ],
  },
  {
    version: "v2.9.2", date: "December 2026",
    label: "Error messages in Turkish",
    items: [
      "Error messages from the server (sign-in, account, games, Fantasy) now appear in your chosen language",
    ],
  },
  {
    version: "v2.9.1", date: "December 2026",
    label: "Legal pages in Turkish",
    items: [
      "Privacy Policy, Terms of Service, Community Guidelines, Affiliate Disclosure and Contact pages are now available in Turkish",
    ],
  },
  {
    version: "v2.9.0", date: "December 2026",
    label: "Card Duel in Turkish",
    items: [
      "Card Duel is now fully available in Turkish: every tab, card label and match log line",
    ],
  },
  {
    version: "v2.8.0", date: "December 2026",
    label: "Card Duel",
    items: [
      "New game: Card Duel. Build a 12-card deck of real players under the salary cap, then outcoach your opponent over four quarters",
      "Play the AI, a friend with a room code, ranked matches with an Elo rating, or a 3–4 player Cup",
      "Daily challenge with the same card pool for everyone, and a History ladder against ten real championship rosters",
    ],
  },
  {
    version: "v2.7.26", date: "December 2026",
    label: "Sharper corners",
    items: [
      "Panels, buttons and menus across the site are back to the crisp, square-cornered look; the player card keeps its signature cut corner",
    ],
  },
  {
    version: "v2.7.25", date: "December 2026",
    label: "Cap Space cards",
    items: [
      "Cap Space ratings now sit neatly under each card on phones, and long values in Deal or Dunk and Higher/Lower no longer spill over",
    ],
  },
  {
    version: "v2.7.23", date: "December 2026",
    label: "Primary Arch in Turkish",
    items: [
      "The whole site, from player pages and Fantasy to every game, now speaks Turkish; switch with the EN · TR button in the top bar",
    ],
  },
  {
    version: "v2.7.22", date: "December 2026",
    label: "Türkçe: Lineup game",
    items: [
      "The whole Lineup game, from the draft to the season sim and playoffs, is now available in Turkish",
    ],
  },
  {
    version: "v2.7.21", date: "December 2026",
    label: "Language switch everywhere",
    items: [
      "The EN · TR switch is now in the top bar on every page, on phones too",
      "Predictions, Guess and most Lineup game modes are now available in Turkish",
    ],
  },
  {
    version: "v2.7.20", date: "December 2026",
    label: "Türkçe: daily games",
    items: [
      "All daily games, including Cap Space, Higher/Lower and Deal or Dunk, are now available in Turkish",
    ],
  },
  {
    version: "v2.7.19", date: "December 2026",
    label: "Türkçe: Fantasy",
    items: [
      "Every Fantasy tool is now available in Turkish, from Rankings and the Mock draft to Trade and This week",
      "With Turkish selected, the League Assistant answers in Turkish",
    ],
  },
  {
    version: "v2.7.18", date: "December 2026",
    label: "Cap Space",
    items: [
      "Cap Space, a new daily game: pick any five of 25 players across five salary tiers under one budget, then see how your lineup plays against the day's house team",
    ],
  },
  {
    version: "v2.7.17", date: "December 2026",
    label: "Türkçe: explore and compare",
    items: [
      "Explore, Compare, Affinity, Lineups, Glossary, Methodology and the Leaderboard are now available in Turkish",
    ],
  },
  {
    version: "v2.7.15", date: "December 2026",
    label: "Türkçe: players",
    items: [
      "Player lists, player profiles and player cards are now available in Turkish, including the G League, NCAA and EuroLeague lists",
      "Short Turkish descriptions for all 12 core archetypes",
    ],
  },
  {
    version: "v2.7.13", date: "December 2026",
    label: "Türkçe: home and account",
    items: [
      "Home, sign in, sign up, password reset, Settings and Profile are now available in Turkish",
      "Dates follow your language",
    ],
  },
  {
    version: "v2.7.12", date: "December 2026",
    label: "Türkçe, first steps",
    items: [
      "New EN · TR switch in the top bar and the mobile menu; the site follows your browser language the first time",
      "Menus, navigation, footer and error pages now come in Turkish; the pages themselves follow step by step",
    ],
  },
  {
    version: "v2.7.6", date: "December 2026",
    label: "Yahoo across Fantasy",
    items: [
      "Connect Yahoo straight from the Fantasy home screen or from Settings",
      "Use your Yahoo roster in the Simulator, Trade and This week tools",
    ],
  },
  {
    version: "v2.7.5", date: "December 2026",
    label: "Connect your Yahoo league",
    items: [
      "League Assistant: connect your Yahoo Fantasy league and import every team, roster and scoring setting, no screenshots needed",
      "Your league refreshes daily, or tap Sync now",
    ],
  },
  {
    version: "v2.7.4", date: "December 2026",
    label: "Play-by-play checks",
    items: [
      "Behind the scenes: play-by-play points now match the box score in older games too",
    ],
  },
  {
    version: "v2.7.3", date: "December 2026",
    label: "A faster front door",
    items: [
      "The home page fits on one screen: tap anywhere on a section to enter it",
      "Behind the scenes: weekly and nightly data tables for our social posts",
      "Play-by-play checks now count points correctly",
    ],
  },
  {
    version: "v2.7.2", date: "December 2026",
    label: "Play-by-play groundwork",
    items: [
      "Behind the scenes: checks and tooling for the upcoming play-by-play data (no visible changes yet)",
    ],
  },
  {
    version: "v2.7.1", date: "December 2026",
    label: "Season picks and tidier prediction lists",
    items: [
      "Guess is now Season picks, inside Predictions; old links still work",
      "Your MVP, All-Star and All-NBA lists: cards fit their slots and no longer overlap or jump",
      "G-League data now updates every day once the regular season starts",
    ],
  },
  {
    version: "v2.7.0", date: "December 2026",
    label: "Online rooms survive updates",
    items: [
      "Race, Duel, Showdown and Chemistry Draft rooms now survive site updates: reconnect and your board is back",
      "Online games show when a player is offline and reconnecting",
      "Daily Player now has height clues for older players too, and loads faster on the first visit",
      "Deal or Dunk and Daily Player: one daily board per player, as intended",
      "RankIt: the German Super Cup shows up again",
    ],
  },
  {
    version: "v2.6.4", date: "December 2026",
    label: "RankIt football fixes",
    items: [
      "RankIt: football matches that already started no longer show as upcoming",
    ],
  },
  {
    version: "v2.6.3", date: "December 2026",
    label: "Online game modes and new college and EuroLeague season",
    items: [
      "Higher / Lower Race, Daily Player Duel and Deal or Dunk Showdown: play the daily games live against 2 to 4 friends",
      "Daily Player suggestions now appear right under the box, from the first letter",
      "Game pages are wider, cards show the player's season, and each game has its own menu icon",
      "NCAA and EuroLeague 2026-27 players are in, and league pages open on the newest season",
      "Fantasy assistant: teams on the left, chat on the right, and trade ideas the other side could actually accept; ask about any trade you like",
      "RankIt: football fixtures and scores update again",
    ],
  },
  {
    version: "v2.6.1", date: "December 2026",
    label: "Game pages scroll again",
    items: [
      "Predictions, Chemistry, Higher / Lower, Daily Player and Deal or Dunk pages scroll again instead of cutting off at the bottom",
    ],
  },
  {
    version: "v2.6.0", date: "December 2026",
    label: "Predictions and online Chemistry Draft",
    items: [
      "Games: Predictions, a data-driven MVP ladder, All-Star and All-NBA teams and award races",
      "Build your own MVP, All-Star and All-NBA picks: drag player cards on desktop, tap and search on mobile, then share them and compare with the community",
      "Chemistry Draft: play online with 2 to 4 friends, snake-draft a five and see whose fits best",
    ],
  },
  {
    version: "v2.5.2", date: "December 2026",
    label: "Real player cards in every game",
    items: [
      "Higher / Lower, Chemistry, Daily Player and Deal or Dunk now use the site's player cards, sized to fit each game",
      "Hidden details stay hidden: the Daily Player card shows a question mark until the game ends",
    ],
  },
  {
    version: "v2.5.1", date: "December 2026",
    label: "Share your fantasy league",
    items: [
      "Fantasy League assistant: invite your league mates with a link, everyone asks their own questions about the same rosters",
      "Chemistry Puzzle's daily puzzle works again early in the season",
    ],
  },
  {
    version: "v2.5.0", date: "December 2026",
    label: "Deal or Dunk, and Chemistry is back",
    items: [
      "Games: Deal or Dunk, open boxes of player-seasons and decide whether to take the Banker's offer",
      "Deal or Dunk Lineup mode: one box per position, scored on how well your five fit together",
      "Chemistry Puzzle loads again, and the Lineups and Affinity pages open faster",
      "Fantasy League assistant: clearer message when a screenshot can't be read, and faster follow-up answers",
    ],
  },
  {
    version: "v2.4.0", date: "December 2026",
    label: "Two more daily games and a fantasy league assistant",
    items: [
      "Games: Chemistry Puzzle, pick the best five from ten daily players and see how close you got to the best lineup",
      "Games: Daily Player, find the hidden player in eight guesses with archetype, team, decade, position, height and peak hints",
      "Fantasy: League assistant, upload screenshots of your league's teams and ask for trade ideas and the best free agents",
    ],
  },
  {
    version: "v2.3.0", date: "December 2026",
    label: "Daily games: Higher / Lower",
    items: [
      "Games: Higher / Lower, two player-seasons and one question: higher overall, more of an archetype, more points or higher BPM",
      "Ten daily questions shared by everyone, plus an endless mode that ends at the first miss",
      "A new Daily games section on the Games page and in the menu, with streaks and a shareable result",
    ],
  },
  {
    version: "v2.2.2", date: "December 2026",
    label: "Player of the Match fixed on RankIt",
    items: [
      "RankIt: the Player of the Match picker now lists players for NBA and historical games, on the web and on phones",
      "RankIt: after a quick rating, a hint points to where Player of the Match and respect live",
      "RankIt: quick rate on the web now has Log & choose, which saves your rating and opens the Player of the Match picker",
    ],
  },
  {
    version: "v2.2.1", date: "December 2026",
    label: "NBA playoffs since 1984 on RankIt",
    items: [
      "RankIt: every NBA playoff game from 1984 to 2025 (3,290 games) is in the catalog, ready to rate",
      "RankIt: searches like \"Spurs Seattle 2005\" match the year a game was played as well as the season",
    ],
  },
  {
    version: "v2.2.0", date: "December 2026",
    label: "Every NBA game since 1983 on RankIt, plus fantasy trade ideas",
    items: [
      "RankIt: every NBA regular-season game from 1983-84 to 2024-25 is in the catalog, ready to rate, with old team names linked to today's franchises",
      "RankIt: team pages have a season picker, and searches like \"Rockets Spurs 2004\" find the game",
      "RankIt: team pages and team searches show past matches again, with upcoming matches in their own list",
      "RankIt: Player of the Match voting now opens for basketball matches too",
      "RankIt: older matches can be added to the catalog and show their date without a made-up kickoff time",
      "Fantasy: Trade ideas suggests 1-for-1 and package trades built on Sell high / Buy low signals",
    ],
  },
  {
    version: "v2.1.0", date: "December 2026",
    label: "Basketball only, three ways in, and ADP vs actual",
    items: [
      "Primary Arch is now basketball only. The football section is gone, and old football links open the home page",
      "The home page has three entries: Basketball Analysis (scouting across four leagues, Explore, Lineups), Games (Lineup Builder, Predictions with Season picks, Leaderboard, Fantasy Basketball) and RankIt",
      "The sidebar switch now moves between Analysis and Games instead of between sports",
      "Current-season archetypes fixed: every player can carry all twelve roles again, and early in the season far more players are ranked",
      "Fantasy rankings and player pages now show the same archetype",
      "Fantasy: ADP vs actual compares preseason ADP with value so far this season, with Steal, Bust and Waiver gem calls and Sell high / Buy low signals",
    ],
  },
  {
    version: "v2.0.0", date: "October 2026",
    label: "A new look, real accounts, and the team simulation in fantasy",
    items: [
      "The whole site redesigned on one visual language: flat panels on a fine grid, mono labels, one gold action per screen. Players, lineups, Explore, Compare, Affinity, the glossary, legal pages and every admin page share it",
      "One filter column for every player list (NBA, G League, NCAA, EuroLeague and football) that collapses to give the cards more room, and opens as a sheet on a phone",
      "New player profiles: NBA profiles now show rank, age, a plain-language read of the role with the metrics behind it, the last three seasons and how many real lineups the player appears in. Football players get their own profile page with a role profile against their position, season-by-season per-90 numbers and similar players",
      "Football squad chemistry shows how each line (goalkeeper, defence, midfield, attack) contributes and which real eleven your XI is closest to",
      "Settings: change your username, change your email through a confirmation link, change your password, turn Google sign-in off or back on, and ask for a copy of your data. A new Leaderboard page lists the best runs for basketball and football, and your own rank shows on your profile",
      "A maintenance page that explains when we are back, and an error page with a reference you can quote",
      "Fantasy gets a team simulation as a second opinion. It plays every team through 100 seasons with injuries, rotation minutes and shared usage. Choose Model, Simulation or Blend on rankings, player pages and the draft tools; the choice is saved in the link. Rankings can list the players where the two differ by 2 or more fantasy points a game. In our tests the simulation ties the model on stat error and the blend does slightly better, and picks under the simulation are marked as untested for drafting",
      "Fantasy season simulator, trade analyzer and This week now run on the team simulation, say so, and fall back to the simpler model with a note when it is not ready",
      "A Methodology page that explains archetypes, ratings, percentiles, data sources and the limits, plus a clearer fantasy methodology",
      "Games: the court keeps its shape on any screen, Same Screen now spins and locks the team and season like single player, and the home page lost its decorative balls",
    ],
  },
  // v1.5.0 notlarından (b33b267, 31 Temmuz) bu yana bu dala giren 214 commit,
  // kullanıcıya görünen haliyle gruplandı. RankIt'in kendi sürüm notları ayrı.
  {
    version: "v1.6.0", date: "September 2026",
    label: "Football, fantasy basketball, and a redesigned site",
    items: [
      "Two sports on one site: everything basketball now lives under /basketball, a new football section under /football, and the home page lets you pick. Every old link still redirects to its new address",
      "Football is live: Europe's big five leagues across ten seasons, 24 archetypes built for each phase of the game, player cards with licensed cut-out photos and credits, a glossary generated straight from the scoring engine, and an About page that says what the numbers can and can't tell you",
      "Squad chemistry for football, measured rather than assumed — every XI is ranked against the 28,388 starting elevens clubs actually fielded, and the page is honest that chemistry doesn't predict results on its own",
      "Football Spin & Build: draft an eleven from spun seasons and clubs, hire a manager, then play a full league season whose goal model is fitted to real matches (home advantage comes out at +0.31 goals). Same Screen, With a Friend rooms and Online head-to-heads are played as two-legged ties, with extra time and penalties, resolved on the server",
      "Basketball fantasy, brand new: rankings for 9-cat, 8-cat and points leagues with G- and Z-scores, punting and tiers; projections with honest ranges from game logs, backtested against a season they never saw; a draft plan for your slot, a mock draft with a graded result, a live draft assistant, a schedule heatmap, and saved leagues and drafts",
      "Online Opponent is live: matchmaking against another fan, or Board Challenge — draft against the 25 best Salary Cap rosters ever submitted. Rosters can now be saved to your profile",
      "Rewrite History grew up: it now replays the whole league on the real schedule, every one of the 30 rosters simulated, through a real play-in and playoff bracket with box scores, awards and a champion",
      "The whole site redesigned: a sidebar you can collapse, one sport switch, player lists with a filter column, archetype counts and Load more (football used to load 600 cards at once), a new player profile with a career chart and similar players, and a new Explore map, Compare and Affinity heat map",
      "The game screens rebuilt for both sports — mode select, draft, coach pick, results, rooms and lobbies — with no page asking you to scroll on arrival, and every game playable on a phone",
      "Numbers labelled for what they are: Lineup Fit is a score out of 100, not a percentile; football chemistry is shown as a percentile only where it truly is one; role similarity and head-to-head bars say how they're drawn",
      "Accounts: new sign-in and sign-up screens, delete your own account from the web, new passwords of 6–18 characters, and a profile that keeps basketball rosters and football squads apart",
      "Security hardening: stricter sign-in and rate limits, sanitised blog content, signed image uploads, and a test that keeps API keys out of the web bundle",
      "Blog, legal pages and contact rebuilt: a featured post and read times on the blog, one reading layout for the (still draft) legal pages, and a contact page that opens a ready-to-send email",
      "Admin: a Data page that shows how fresh every source is and refreshes the NBA season (the old sidebar button never had the rights to), one tab bar for every admin page, and confirmation before anything is deleted",
      "RankIt, our match-rating app, launched alongside: a web version at /rankit and Android alpha builds up to 0.7.1",
    ],
  },
  {
    version: "v1.5.0", date: "Late July 2026",
    label: "With a Friend (Online) live, counter-jokers, real award badges",
    items: [
      "With a Friend is live — the fourth and final promised mode. Draft head-to-head against another player over a real-time connection, complete with room codes, a live \"opponent's connection dropped\" banner if they disconnect, and game state that survives a server restart",
      "New Counter-Joker system, shared by Same Screen and With a Friend: while your opponent is on the clock, an automatic pop-up offers three one-time answers — BAN (block a player from their pick), Force Team, or Force Year (make them re-spin) — instead of a single all-purpose BAN button",
      "A full How to Play guide, reachable from the mode-select screen: three tiles covering every archetype and modifier, every joker and counter-joker, and a plain-language breakdown of the rating engine's actual weights plus each simulation era's meta",
      "Player cards now show real career hardware — MVP, DPOY, Finals MVP, championship rings, and Sixth Man of the Year — as visible badges, both on the main site and inside every game mode; also fixed a name-matching bug that had silently hidden these awards for any player with an accented name (Nikola Jokić's three MVPs, for one)",
      "Position-fit penalties (−10% for a secondary spot, −25% elsewhere) are now shown wherever you place a player in Same Screen and With a Friend, matching what Single Player already showed — placing someone out of position was silently costing rating with no on-screen warning",
      "The Lineups page and every game mode now share one scoring formula end to end, closing a real ~30-point gap where an identical 5-man lineup could grade wildly differently depending on where it was built; the Lineups page also now splits Defense into separate Rim Protection and Perimeter Defense, matching the game's own pillars",
      "NBA scoring now pulls in more real tracking data (fixing an under-weighted Engine archetype and a completely unscored Speed archetype) and extends full percentile-based scoring — the same rigor the current season gets — back through every tracking-era season, 2013-14 to today",
      "G-League and NCAA no longer score the Initiator archetype, since neither league's data includes the optical tracking it depends on — a note explains why on both league pages instead of silently showing a diluted score",
      "Versatility, lineup affinity, and duo compatibility are now computed from live data end to end — the previous versions had drifted weeks stale and, in one case, disagreed with each other depending on which page you checked",
      "Bench coverage indicators and click-for-details player popups reconnected across all three playable modes",
    ],
  },
  {
    version: "v1.4.0", date: "July 2026",
    label: "Four game modes, Same Screen head-to-head, BAN joker",
    items: [
      "The Lineup Builder now opens on a mode-select screen: Single Player (live), Same Screen (live), With a Friend and Online Opponent (both marked Coming Soon — arriving with the rebrand)",
      "New mode: Same Screen — two players draft head-to-head on one device. Every round the wheel spins once for both; you draft from the same shared roster in snake order, so going second one round means going first the next",
      "New joker, exclusive to head-to-head play: BAN. While your opponent is on the clock, spend it to block one player from their pick — but if they respond with any joker of their own, your ban is voided (though it's still spent)",
      "No court in Same Screen — with two players sharing one screen, the layout is two side-by-side mobile-style panels instead, each with its own 9-man roster, 5 solo jokers, and the shared BAN",
      "Single Player's start screen re-centered, plus a layout bug where the Role-15% score segment could overflow its card is fixed",
      "Shared game UI pieces (spin wheel, lineup slots, player rows, joker buttons, info modal) split out into their own reusable files so Same Screen and Single Player stay in sync instead of drifting apart",
    ],
  },
  {
    version: "v1.0.0", date: "June – July 2026",
    label: "Launch — multi-league archetype engine and Lineup Builder game",
    items: [
      "12 core archetypes plus modifier tags, percentile-based scoring so players are comparable across eras and leagues instead of by raw stats",
      "Four leagues live: NBA (current + full historical back to 1983), G-League, NCAA, and EuroLeague — each scored within its own league percentiles, with real season/team/conference/tier filters",
      "Prospect grading (floor/ceiling/grade/tier) and a comparables engine ('projects like a young X', matched against the 1983+ NBA rookie-season pool)",
      "Lineup & duo compatibility engine, and an archetype affinity matrix (partly grounded in real NBA lineup outcome data for the current season)",
      "Lineup Builder game: spin-and-draft 9-man rosters across any era, Classic or Salary Cap mode, jokers, a coach draft, and a full 82-game + playoff season simulation with awards, dynasties, and a leaderboard",
      "Accounts, admin panel, blog/CMS, community tag corrections, and the full Primary Arch dark brand system across every page",
    ],
  },
];

const SECTIONS = [
  { k: "s0" },
  { k: "s1", link: "/basketball/glossary" },
  { k: "s2", link: "/basketball/methodology" },
  { k: "s3", link: "/basketball/lineups" },
  { k: "s4", link: "/basketball/players" },
  { k: "s5" },
];

const FACTS = [
  { v: CORE_COMPONENTS.length, k: "core", c: "#FFB11B" },
  { v: MODIFIER_COMPONENTS.length, k: "mods", c: "#60a5fa" },
  { v: "1983", k: "first", c: "#4ade80" },
  { v: 4, k: "leagues", c: "#fb7185" },
];

function Release({ entry, first }) {
  const [open, setOpen] = useState(first);
  return (
    <div className={`fa-rel${open ? " open" : ""}`}>
      <button onClick={() => setOpen(o => !o)} aria-expanded={open}>
        <b style={first ? { color: "#FFB11B" } : undefined}>{entry.version}</b>
        <span>{entry.date}</span>
      </button>
      <p className="lbl">{entry.label}</p>
      {open && <ul>{entry.items.map((it, i) => <li key={i}>{it}</li>)}</ul>}
    </div>
  );
}

export default function AboutContent() {
  const { t, lang } = useLang();
  return (
    <div className="fg-page" lang={lang}>
      <div className="fg-inner">
        <ExploreHeader title="Fundamentals" active="about" tabs={FUNDAMENTALS_TABS} />

        <div className="fa-grid">
          <div className="fa-main">
            {SECTIONS.map(s => (
              <section key={s.k}>
                <h2>{t(`ab.${s.k}.h`)}</h2>
                <p>{t(`ab.${s.k}.p`, { core: CORE_COMPONENTS.length, mods: MODIFIER_COMPONENTS.length })}</p>
                {s.link && <Link to={s.link}>{t(`ab.${s.k}.l`)} →</Link>}
              </section>
            ))}
            <section className="fa-by">
              <h2>{t("ab.by")}</h2>
              <p><span className="av">GG</span>Gökdeniz Gören</p>
            </section>
            <p className="fa-disc">{t("ab.disc")}</p>
          </div>

          <aside className="fa-side">
            {FACTS.map(f => (
              <div key={f.k} className="fa-fact">
                <b style={{ color: f.c, textShadow: `0 0 20px ${f.c}55` }}>{f.v}</b>
                <span>{t(`ab.fact.${f.k}`)}</span>
              </div>
            ))}
            <div className="fa-colors">
              <span className="k">{t("ab.colors")}</span>
              <div>
                {Object.entries(ARCHETYPE_COLOR).map(([n, c]) => (
                  <span key={n} lang="en"><i style={{ background: c, boxShadow: `0 0 8px ${c}` }} />{n}</span>
                ))}
              </div>
            </div>
            <div className="fa-releases" lang="en">
              <span className="k" lang={lang}>{t("ab.releases")}</span>
              {CHANGELOG.map((e, i) => <Release key={e.version} entry={e} first={i === 0} />)}
            </div>
          </aside>
        </div>
        <AdSlot />
      </div>
    </div>
  );
}
