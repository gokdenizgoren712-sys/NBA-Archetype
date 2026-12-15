import { useState } from "react";
import { SEO } from "../hooks/useSEO";
import { useLang } from "../contexts/LanguageContext";
import ModeAboutModal from "../game/ModeAboutModal";
import ModeSelect from "../game/ui/ModeSelect";
import DailyGamesStrip from "./daily/DailyGamesStrip";

// Mod seçimi (mockup 3g): dört mod kartı, sırayla Spin & Build, Same Screen,
// With a Friend, Online Opponent. Kart metinleri game/ui/ModeSelect.jsx'te.
// `key` kural pop-up'ının (ModeAboutModal) anahtarı.
const MODES = [
  { key: "single",      path: "/basketball/game/single" },
  { key: "same-screen", path: "/basketball/game/same-screen" },
  { key: "friend",      path: "/basketball/game/friend" },
  { key: "online",      path: "/basketball/game/online" },
];

export default function GameModeSelect() {
  const { t } = useLang();
  const [about, setAbout] = useState(null);
  return (
    <>
      <SEO
        title={t("gm.ms.seo_title")}
        description={t("gm.ms.seo_desc")}
        path="/basketball/game"
      />
      <ModeSelect sport="basketball" modes={MODES} onRules={setAbout} />
      <DailyGamesStrip />
      <ModeAboutModal mode={about} onClose={() => setAbout(null)} />
    </>
  );
}
