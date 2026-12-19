import { Link } from "react-router-dom";
import { useLang } from "../../contexts/LanguageContext";
import "./arcade.css";

// Games ana sayfasındaki "Daily games" kartları — her yeni oyun buraya bir satır ekler.
const DAILY_GAMES = [
  { to: "/basketball/game/higher-lower", k: "hl" },
  { to: "/basketball/game/chemistry", k: "chem" },
  { to: "/basketball/game/daily-player", k: "dp" },
  { to: "/basketball/game/predictions", k: "pred" },
  { to: "/basketball/game/deal", k: "deal" },
  { to: "/basketball/game/cap-space", k: "cap" },
];

export default function DailyGamesStrip() {
  const { t } = useLang();
  return (
    <section className="ax ax-strip" aria-labelledby="ax-daily-h">
      <p className="ax-eyebrow" id="ax-daily-h">{t("gm.strip.h")}</p>
      <div className="ax-strip-grid">
        {DAILY_GAMES.map((g) => (
          <Link key={g.to} to={g.to} className="ax-strip-card">
            <span className="ax-eyebrow">{t(`gm.strip.${g.k}.tag`)}</span>
            <strong>{t(`gm.strip.${g.k}.title`)}</strong>
            <span className="ax-sub">{t(`gm.strip.${g.k}.desc`)}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
