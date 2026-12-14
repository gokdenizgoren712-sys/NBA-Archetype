import { Link } from "react-router-dom";
import "./arcade.css";

// Games ana sayfasındaki "Daily games" kartları — her yeni oyun buraya bir satır ekler.
const DAILY_GAMES = [
  { to: "/basketball/game/higher-lower", title: "Higher / Lower", desc: "Two player-seasons, one question. Ten daily rounds or an endless streak.", tag: "Daily · Endless" },
  { to: "/basketball/game/chemistry", title: "Chemistry Puzzle", desc: "Ten players, one best five. How close can you get to the perfect lineup?", tag: "Daily · Practice" },
  { to: "/basketball/game/daily-player", title: "Daily Player", desc: "One hidden player a day. Eight guesses, seven clues per guess.", tag: "Daily · Practice" },
  { to: "/basketball/game/predictions", title: "Predictions", desc: "MVP ladder, All-Star and All-NBA teams, award races — our model's picks, updated daily.", tag: "Updated daily" },
  { to: "/basketball/game/deal", title: "Deal or Dunk", desc: "26 hidden player-seasons. Keep your box or take the banker's offer.", tag: "Daily · Practice" },
  { to: "/basketball/game/cap-space", title: "Cap Space", desc: "25 cards, five salary tiers, one budget. Pick any five and take on the house team.", tag: "Daily" },
];

export default function DailyGamesStrip() {
  return (
    <section className="ax ax-strip" aria-labelledby="ax-daily-h">
      <p className="ax-eyebrow" id="ax-daily-h">Daily games · new puzzle every day</p>
      <div className="ax-strip-grid">
        {DAILY_GAMES.map((g) => (
          <Link key={g.to} to={g.to} className="ax-strip-card">
            <span className="ax-eyebrow">{g.tag}</span>
            <strong>{g.title}</strong>
            <span className="ax-sub">{g.desc}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
