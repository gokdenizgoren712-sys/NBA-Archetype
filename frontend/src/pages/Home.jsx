import { useNavigate } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { Button } from "../components/ui";
import "./home.css";

// ── Kök ana ekran ───────────────────────────────────────────────────────────
// Üç giriş: Basketball Analysis, Games, RankIt. Futbol 2026-12'de kaldırıldı;
// Games (oyunlar + Fantasy Basketball) eskiden futbolun durduğu ikinci kartta,
// RankIt alttaki şeritten üçüncü karta çıktı. Kart yapısı eski spor seçimiyle
// aynı (çizgi sanatı, üç özellik satırı, çipler, giriş düğmesi). Kartlar subgrid:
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
    art: "court",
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
    art: "play",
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
    art: "card",
  },
];

// Çizgi sanatı: yalnız çizgiler; vurgu (.ball) kart aksanında.
function Art({ kind }) {
  if (kind === "court") {
    return (
      <svg viewBox="0 0 260 150" className="ss-art" aria-hidden="true">
        <rect x="14" y="14" width="232" height="122" />
        <path d="M130 14v122" />
        <circle cx="130" cy="75" r="18" />
        <rect x="14" y="48" width="44" height="54" /><rect x="202" y="48" width="44" height="54" />
        <path d="M14 30h20a45 45 0 0 1 0 90H14M246 30h-20a45 45 0 0 0 0 90h20" />
        <circle className="ball" cx="96" cy="52" r="5" />
      </svg>
    );
  }
  if (kind === "play") {
    // Taktik tahtası: X/O ve hareket okları.
    return (
      <svg viewBox="0 0 260 150" className="ss-art" aria-hidden="true">
        <rect x="14" y="14" width="232" height="122" />
        <rect x="88" y="14" width="84" height="56" />
        <path d="M108 70a22 22 0 0 0 44 0" />
        <path d="M40 14v34a90 90 0 0 0 180 0V14" />
        <circle cx="70" cy="108" r="7" /><circle cx="190" cy="108" r="7" /><circle cx="130" cy="122" r="7" />
        <path d="M62 34l10 10M72 34L62 44M188 34l10 10M198 34l-10 10" />
        <path className="ball" d="M70 100C80 80 100 70 118 64" />
        <path className="ball" d="M112 60l7 4-4 7" />
        <path d="M190 100c-8-18-24-30-40-34" strokeDasharray="4 4" />
      </svg>
    );
  }
  // RankIt: maç kartı + puan yıldızları.
  return (
    <svg viewBox="0 0 260 150" className="ss-art" aria-hidden="true">
      <path d="M50 22h132l28 26v80H78l-28-26z" />
      <path d="M72 58h50M72 72h80" />
      <circle cx="176" cy="64" r="10" />
      <path className="ball" d="M88 102l4 8 9 1-7 6 2 9-8-5-8 5 2-9-7-6 9-1zM124 102l4 8 9 1-7 6 2 9-8-5-8 5 2-9-7-6 9-1zM160 102l4 8 9 1-7 6 2 9-8-5-8 5 2-9-7-6 9-1z" />
    </svg>
  );
}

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
          <section key={e.key} className="pa-panel ss-card" style={{ "--m": e.accent }} aria-labelledby={`ss-${e.key}`}>
            <div className="ss-card-top">
              <span className="pa-eyebrow">0{i + 1} / {e.short}</span>
              <span className="pa-eyebrow">{e.chips.length} {e.chipsLabel.toLowerCase()}</span>
            </div>
            <div className="ss-art-wrap"><Art kind={e.art} /></div>
            <h2 id={`ss-${e.key}`} className="ss-title">{e.title}<b>.</b></h2>
            <p className="ss-blurb">{e.blurb}</p>
            <ul className="ss-feats">
              {e.features.map(([t, d], n) => (
                <li key={t}><span className="n">0{n + 1}</span><div><b>{t}</b><span>{d}</span></div></li>
              ))}
            </ul>
            <div className="ss-card-foot">
              <ul className="ss-leagues" aria-label={e.chipsLabel}>{e.chips.map((c) => <li key={c} className="pa-chip">{c}</li>)}</ul>
              <Button variant="outline" size={48} className="ss-enter" onClick={() => navigate(e.path)}>Enter {e.short} →</Button>
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
