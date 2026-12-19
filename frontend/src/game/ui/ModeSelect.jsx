import { useNavigate } from "react-router-dom";
import { useLang } from "../../contexts/LanguageContext";
import GameStage from "./GameStage";
import { sportTheme } from "./sportTheme";

// Mod seçimi (mockup 3g / 4g). Metin mockup'tan: final, değiştirilmez.
const ROUTES = [
  "M14 50 C60 50 70 14 110 20 S160 40 184 16",
  "M14 50 C50 20 90 60 120 30 S170 20 184 16",
  "M14 50 L70 50 L100 18 L184 16",
  "M14 50 C40 10 80 10 100 34 S150 58 184 16",
];
const NUMS = ["01", "02", "03", "04"];
const LIVE = [false, false, true, true];

// modes: [{ key, path }] — sırayla Spin & Build, Same Screen, With a Friend, Online.
export default function ModeSelect({ sport, modes, onRules }) {
  const navigate = useNavigate();
  const th = sportTheme(sport);
  const { t } = useLang();
  return (
    <GameStage sport={sport}>
      <header className="sb-modes-head">
        <div>
          <p className="sb-mono sb-eyebrow">{t("gm.sel.eyebrow")}</p>
          <h1 className="sb-h1 lg">{t("gm.sel.h1")} <span className="sb-accent">/ {t(`gm.sel.sport.${sport}`)}</span></h1>
        </div>
        <p className="sb-modes-sub">{t("gm.sel.sub")}</p>
      </header>
      <div className="sb-modes-grid">
        {modes.map((m, i) => {
          const c = { num: NUMS[i], title: t(`gm.sel.m${i}.title`), desc: t(`gm.sel.m${i}.desc`), tag: t(`gm.sel.m${i}.tag`), live: LIVE[i] };
          const go = () => navigate(m.path);
          return (
            <article key={m.key} className={`sb-mode${i === 0 ? " primary" : ""}`}
              role="link" tabIndex={0} aria-label={`${c.title} — ${c.tag}`}
              onClick={go} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && go()}>
              <div className="sb-mode-main">
                <div className="sb-mode-meta">
                  <span>{t("gm.sel.play_n", { n: c.num })}</span><span className="tag">{c.tag}</span>
                  {c.live && <span className="live">{t("gm.sel.live")}</span>}
                </div>
                <h2 className="sb-mode-title">{c.title}</h2>
                <p className="sb-mode-desc">{c.desc}</p>
              </div>
              <svg className="sb-mode-route" viewBox="0 0 200 64" aria-hidden="true">
                <path d={ROUTES[i]} fill="none" stroke="var(--sb-accent)" strokeWidth="2" strokeDasharray="5 4" />
                <circle cx="14" cy="50" r="5" fill="none" stroke="#fff" strokeWidth="2" />
                <path d="M180 12l10 10m0-10l-10 10" stroke="var(--sb-accent)" strokeWidth="2" />
              </svg>
              <div className="sb-mode-foot">
                <button type="button" className="sb-mode-rules"
                  onClick={(e) => { e.stopPropagation(); onRules?.(m); }}>{t("gm.sel.rules")}</button>
                <span className="sb-btn" aria-hidden="true">{t("gm.sel.play")}</span>
              </div>
            </article>
          );
        })}
      </div>
    </GameStage>
  );
}
