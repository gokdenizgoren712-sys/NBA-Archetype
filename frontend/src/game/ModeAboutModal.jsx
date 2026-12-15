import { useNavigate } from "react-router-dom";
import { useLang } from "../contexts/LanguageContext";
import {
  TargetIcon, WheelIcon, CoachIcon, TrophyIcon, CardsIcon, WarnIcon,
  CapIcon, UsersIcon, LinkIcon, DnaIcon, LoopIcon, StarIcon,
} from "./GameIcons";
import RulesSheet from "./RulesSheet";
import "./game.css";

// ── Moda özel "About" pop-up'ı ─────────────────────────────────────────────
// Eskiden hem giriş ekranında hem her oyunun kendi ana ekranında ayrı bir
// "How to Play" modalı vardı; aynı bilgi iki yerde duruyordu. Artık tek yer
// burası: her mod kartının ⓘ düğmesi kendi kurallarını açıyor.
//
// İçerik uydurulmuyor — akış ve sayılar oyunun kendi kodundan (lineupScore,
// salary.js, useCounterJoker, headToHead) geliyor.

const SCORE = [["q", "45%", "#60a5fa"], ["c", "40%", "#4ade80"], ["h", "15%", "#FFB11B"]];

// Metinler i18n/games.* içinde (gm.about.<mod>.f<i>/x<i>); burada yalnız simge ve renk durur.
const MODES = {
  single: {
    flow: [TargetIcon, WheelIcon, CoachIcon, TrophyIcon],
    extras: [[CardsIcon, "#f0abfc"], [CapIcon, "#4ade80"], [DnaIcon, "#60a5fa"]],
  },
  "same-screen": {
    flow: [TargetIcon, LoopIcon, UsersIcon, TrophyIcon],
    extras: [[CapIcon, "#4ade80"], [CardsIcon, "#f0abfc"], [WarnIcon, "#f87171"]],
  },
  friend: {
    flow: [LinkIcon, LoopIcon, UsersIcon, TrophyIcon],
    extras: [[CapIcon, "#4ade80"], [CardsIcon, "#f0abfc"], [WarnIcon, "#f87171"]],
  },
  online: {
    flow: [UsersIcon, TargetIcon, LoopIcon, TrophyIcon],
    extras: [[CapIcon, "#4ade80"], [CardsIcon, "#f0abfc"], [StarIcon, "#FFB11B"]],
  },
};

// Mockup 6x: her modda aynı beş adım; moda özel ayrıntılar "More about this mode" altında.
const STEP_COUNT = 5;

export default function ModeAboutModal({ mode, onClose }) {
  const navigate = useNavigate();
  const { t } = useLang();
  if (!mode) return null;
  const cfg = MODES[mode.key];
  const modeTitle = mode.title || t(`gm.about.title.${mode.key}`);
  if (!cfg) return null;
  const k = mode.key;
  const steps = Array.from({ length: STEP_COUNT }, (_, i) => ({ b: t(`gm.about.step${i}.b`), t: t(`gm.about.step${i}.t`) }));

  // Handoff 17c: anahtar/değer satırları. İçerik aynı, yalnız sunum değişti.
  const sections = [
    { title: t("gm.about.sec.flow"), rows: cfg.flow.map((_, i) => ({ k: t(`gm.about.${k}.f${i}.k`), v: t(`gm.about.${k}.f${i}.v`) })) },
    { title: t("gm.about.sec.diff"), rows: cfg.extras.map(([, c], i) => ({ k: t(`gm.about.${k}.x${i}.k`), v: t(`gm.about.${k}.x${i}.v`), c })) },
    { title: t("gm.about.sec.score"), rows: SCORE.map(([id, w, c]) => ({ k: `${t(`gm.about.score.${id}.name`)} · ${w}`, v: t(`gm.about.score.${id}.v`), c })) },
  ];
  return (
    <RulesSheet sport="basketball" title={t("gm.about.rules_title")} sub={t("gm.about.sub", { mode: modeTitle, tagline: t(`gm.about.${k}.tagline`) })}
      steps={steps} sections={sections}
      footnote={t("gm.about.foot")}
      cta={mode.path ? { label: t("gm.about.start", { mode: modeTitle }), onClick: () => navigate(mode.path) } : null}
      onClose={onClose} />
  );
}
