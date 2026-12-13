import { useNavigate } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { Button } from "../components/ui";
import "./home.css";

// ── Kök ana ekran ───────────────────────────────────────────────────────────
// Üç giriş: Basketball Analysis, Games, RankIt. Futbol 2026-12'de kaldırıldı;
// Games (oyunlar + Fantasy Basketball) eskiden futbolun durduğu ikinci kartta,
// RankIt alttaki şeritten üçüncü karta çıktı. Kart yapısı eski spor seçimiyle
// aynı (üç özellik satırı, çipler, giriş düğmesi). 2026-12: çizgi sanatı kaldırıldı
// (sayfa kaydırmadan sığsın), kartın tamamı tıklanır. Kartlar subgrid:
// başlık iki satıra kaysa da özellik satırları ve düğmeler hizada kalır. Kabuk yok
// (App `bare`), logo + hesap PageBar'da.

const ENTRIES = [
  {
    key: "analysis", title: "Basketball Analysis", short: "Analysis", path: "/basketball/players", accent: "#FFB11B",
    blurb: "Scout every player by what they actually do, not just their position.",
    features: [
      ["Scout", "Four leagues, every player read by archetype."],
      ["Explore", "League map, head-to-head compare and archetype affinity."],
      ["Lineups", "Fit any five together and study real lineups."],
    ],
    chipsLabel: "Leagues",
    chips: ["NBA", "G League", "NCAA", "EuroLeague"],
  },
  {
    key: "games", title: "Games", short: "Games", path: "/basketball/game", accent: "#FFB11B",
    blurb: "Spin a team and an era, draft a lineup, or run your fantasy league.",
    features: [
      ["Lineup Builder", "Spin, draft nine, simulate a season. Solo, same screen or online."],
      ["Season picks", "Pre-season win totals, conference order and the champion, with friends."],
      ["Fantasy Basketball", "Rankings, draft plans, mock drafts and a season simulator."],
    ],
    chipsLabel: "Modes",
    chips: ["Lineup Builder", "Predictions", "Fantasy", "Leaderboard"],
  },
  {
    key: "rankit", title: "RankIt", short: "RankIt", path: "/rankit", accent: "#FFB11B",
    blurb: "Rate every match you watch and follow people whose taste you trust.",
    features: [
      ["Rate", "Score the matches you watch, live or after the whistle."],
      ["Diary", "Keep a match diary and write reviews."],
      ["Lists", "Build lists, hunt collections, follow people."],
    ],
    chipsLabel: "Features",
    chips: ["Diary", "Reviews", "Lists", "People"],
  },
];

export default function Home() {
  const navigate = useNavigate();
  return (
    <div className="ss-page">
      {/* title verilmiyor — SEO bileşeni varsayılan marka başlığını kuruyor. */}
      <SEO
        description="Identify every basketball player's true role. Archetype scouting across the NBA, G League, NCAA and EuroLeague, lineup and fantasy basketball games, plus RankIt for rating the matches you watch."
        path="/"
      />

      <header className="ss-head">
        <div>
          <p className="pa-eyebrow">Choose where to start · 3 sections</p>
          <h1 className="pa-h1">Read the game <span className="sl">/</span> <span className="gd">by archetype</span></h1>
        </div>
        <p className="ss-intro">Scout basketball players by what they actually do, play lineup and fantasy games, or rate the matches you watch.</p>
      </header>

      <div className="ss-sports">
        {ENTRIES.map((e, i) => (
          <section key={e.key} className="pa-panel ss-card" onClick={() => navigate(e.path)} style={{ "--m": e.accent }} aria-labelledby={`ss-${e.key}`}>
            <div className="ss-card-top">
              <span className="pa-eyebrow">0{i + 1} / {e.short}</span>
              <span className="pa-eyebrow">{e.chips.length} {e.chipsLabel.toLowerCase()}</span>
            </div>
            <h2 id={`ss-${e.key}`} className="ss-title">{e.title}<b>.</b></h2>
            <p className="ss-blurb">{e.blurb}</p>
            <ul className="ss-feats">
              {e.features.map(([t, d], n) => (
                <li key={t}><span className="n">0{n + 1}</span><div><b>{t}</b><span>{d}</span></div></li>
              ))}
            </ul>
            <div className="ss-card-foot">
              <ul className="ss-leagues" aria-label={e.chipsLabel}>{e.chips.map((c) => <li key={c} className="pa-chip">{c}</li>)}</ul>
              <Button variant="outline" size={48} className="ss-enter" onClick={(ev) => { ev.stopPropagation(); navigate(e.path); }}>Enter {e.short} →</Button>
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
