import { useNavigate } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { Button } from "../components/ui";
import En from "../components/En";
import { useLang } from "../contexts/LanguageContext";
import "./home.css";

// ── Kök ana ekran ───────────────────────────────────────────────────────────
// Üç giriş: Basketball Analysis, Games, RankIt. Futbol 2026-12'de kaldırıldı;
// Games (oyunlar + Fantasy Basketball) eskiden futbolun durduğu ikinci kartta,
// RankIt alttaki şeritten üçüncü karta çıktı. Kart yapısı eski spor seçimiyle
// aynı (üç özellik satırı, çipler, giriş düğmesi). 2026-12: çizgi sanatı kaldırıldı
// (sayfa kaydırmadan sığsın), kartın tamamı tıklanır. Kartlar subgrid:
// başlık iki satıra kaysa da özellik satırları ve düğmeler hizada kalır. Kabuk yok
// (App `bare`), logo + hesap PageBar'da.

// Metinler i18n/home.{en,tr}.js'te (anahtar: home.<key>.*); burada yalnız yapı. Lig adları marka terimi: <En>.
const ENTRIES = [
  { key: "analysis", path: "/basketball/players", accent: "#FFB11B",
    chips: [["NBA", true], ["G League", true], ["NCAA", true], ["EuroLeague", true]] },
  { key: "games", path: "/basketball/game", accent: "#FFB11B",
    chips: [["home.chip.lineup_builder"], ["home.chip.predictions"], ["home.chip.fantasy"], ["home.chip.leaderboard"]] },
  { key: "rankit", path: "/rankit", accent: "#FFB11B",
    chips: [["home.chip.diary"], ["home.chip.reviews"], ["home.chip.lists"], ["home.chip.people"]] },
];

export default function Home() {
  const navigate = useNavigate();
  const { t, tp } = useLang();
  return (
    <div className="ss-page">
      {/* title verilmiyor — SEO bileşeni varsayılan marka başlığını kuruyor. */}
      <SEO
        description={t("home.seo_desc")}
        path="/"
      />

      <header className="ss-head">
        <div>
          <p className="pa-eyebrow">{t("home.eyebrow")}</p>
          <h1 className="pa-h1">{t("home.title_a")} <span className="sl">/</span> <span className="gd">{t("home.title_b")}</span></h1>
        </div>
        <p className="ss-intro">{t("home.intro")}</p>
      </header>

      <div className="ss-sports">
        {ENTRIES.map((e, i) => {
          const k = (f) => t(`home.${e.key}.${f}`);
          return (
          <section key={e.key} className="pa-panel ss-card" onClick={() => navigate(e.path)} style={{ "--m": e.accent }} aria-labelledby={`ss-${e.key}`}>
            <div className="ss-card-top">
              <span className="pa-eyebrow">0{i + 1} / {k("short")}</span>
              <span className="pa-eyebrow">{tp(`home.${e.key}.count`, e.chips.length)}</span>
            </div>
            <h2 id={`ss-${e.key}`} className="ss-title">{k("title")}<b>.</b></h2>
            <p className="ss-blurb">{k("blurb")}</p>
            <ul className="ss-feats">
              {[1, 2, 3].map((n) => (
                <li key={n}><span className="n">0{n}</span><div><b>{k(`f${n}t`)}</b><span>{k(`f${n}d`)}</span></div></li>
              ))}
            </ul>
            <div className="ss-card-foot">
              <ul className="ss-leagues" aria-label={k("chips_label")}>
                {e.chips.map(([c, brand]) => <li key={c} className="pa-chip">{brand ? <En>{c}</En> : t(c)}</li>)}
              </ul>
              <Button variant="outline" size={48} className="ss-enter" onClick={(ev) => { ev.stopPropagation(); navigate(e.path); }}>{k("enter")}</Button>
            </div>
          </section>
          );
        })}
      </div>
    </div>
  );
}
