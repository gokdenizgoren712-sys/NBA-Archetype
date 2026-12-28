import GameStage from "./GameStage";
import { ERA_UI } from "./eraUi";
import { useLang } from "../../contexts/LanguageContext";

// Adım 1: dönem seç (mockup 3b / mobil 12b). Kart tıklanınca dönem seçilir ve draft başlar.
export default function EraStep({ eras, blurbs, onChoose, onRandom, selectedId, sport = "basketball", eyebrow, lede, className = "" }) {
  const { t } = useLang();
  return (
    <GameStage sport={sport} className={className}>
      <header className="sb-era-head">
        <div>
          <p className="sb-mono sb-eyebrow">{eyebrow ?? t("gm.era.step1", { title: "" }).replace(/^ · /, "")}</p>
          <h1 className="sb-h1">{t("gm.era.pick_title")}</h1>
          <p className="sb-lede">{lede || t("gm.era.default_lede")}</p>
        </div>
        <button type="button" className="sb-btn" onClick={onRandom}>{t("gm.era.random")}</button>
      </header>
      <div className="sb-eras">
        {eras.map((e, i) => {
          const ui = ERA_UI[e.id] || ERA_UI.dead_ball;
          return (
            <button key={e.id} type="button" className="sb-era sb-panel" style={{ "--era": ui.color }}
              aria-pressed={selectedId === e.id} onClick={() => onChoose(e)}>
              <span className="top"><span>{t("gm.era.n", { n: i + 1 })}</span>{selectedId === e.id && <span className="sel">{t("gm.era.selected")}</span>}</span>
              <span className="name">{t(`gm.era.${e.id}.label`)}</span>
              <span className="years">{e.years[0]}–{Math.min(e.years[1], 2026)}</span>
              <span className="desc">{t(`gm.era.${e.id}.blurb`)}</span>
              <span className="fx"><span className="up">▲ {t(`gm.era.${e.id}.up`)}</span><span className="dn">▼ {t(`gm.era.${e.id}.dn`)}</span></span>
            </button>
          );
        })}
      </div>
    </GameStage>
  );
}
