import { useLocation } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import ExploreHeader from "../../components/explore/ExploreHeader";
import LineupsPage from "./LineupsPage";
import DuosTriosPage from "./DuosTriosPage";
import OnOffPage from "./OnOffPage";
import ClosingLineupsPage from "./ClosingLineupsPage";
import ArchetypeFitPage from "./ArchetypeFitPage";
import AssistNetworkPage from "./AssistNetworkPage";
import SignatureMovesPage from "./SignatureMovesPage";
import ShotMapPage from "./ShotMapPage";
import NemesisPage from "./NemesisPage";
import ShotQualityPage from "./ShotQualityPage";
import RapmPage from "./RapmPage";
import FreeThrowsPage from "./FreeThrowsPage";
import "../history/history.css";

export const LAB_TABS = [
  { key: "lineups", path: "/basketball/lab/lineups", label: "Lineups" },
  { key: "duos-trios", path: "/basketball/lab/duos-trios", label: "Duos & Trios" },
  { key: "on-off", path: "/basketball/lab/on-off", label: "On-Off" },
  { key: "closing-lineups", path: "/basketball/lab/closing-lineups", label: "Closing Lineups" },
  { key: "archetype-fit", path: "/basketball/lab/archetype-fit", label: "Archetype Fit" },
  { key: "assist-network", path: "/basketball/lab/assist-network", label: "Assist Network" },
  { key: "signature-moves", path: "/basketball/lab/signature-moves", label: "Signature Moves" },
  { key: "shot-map", path: "/basketball/lab/shot-map", label: "Shot Map" },
  { key: "nemesis", path: "/basketball/lab/nemesis", label: "Nemesis" },
  { key: "shot-quality", path: "/basketball/lab/shot-quality", label: "Shot Quality" },
  { key: "rapm", path: "/basketball/lab/rapm", label: "RAPM" },
  { key: "free-throws", path: "/basketball/lab/free-throws", label: "Free Throws" },
];
const LAB_TITLE = "Lab";
const PAGES = { lineups: LineupsPage, "duos-trios": DuosTriosPage, "on-off": OnOffPage, "closing-lineups": ClosingLineupsPage, "archetype-fit": ArchetypeFitPage,
  "assist-network": AssistNetworkPage, "signature-moves": SignatureMovesPage, "shot-map": ShotMapPage, nemesis: NemesisPage, "free-throws": FreeThrowsPage, "shot-quality": ShotQualityPage, rapm: RapmPage };

/* Lab: oyun-içi (play-by-play) türetilmiş ölçümler. Her sekme kendi URL'sini korur. */
export default function LabHub() {
  const { t, lang } = useLang();
  const { pathname } = useLocation();
  const key = pathname.replace(/\/+$/, "").split("/").pop();
  const active = LAB_TABS.find((x) => x.key === key) || LAB_TABS[0];
  const Page = PAGES[active.key];
  return (
    <div className="ex-page" lang={lang}>
      <SEO title={t(`lab.${active.key}.seo_title`)} description={t(`lab.${active.key}.seo_desc`)} path={active.path} />
      <div className="ex-inner hi">
        <ExploreHeader title={LAB_TITLE} tabs={LAB_TABS} active={active.key} />
        <p className="ex-muted hi-lede">{t(`lab.${active.key}.lede`)}</p>
        <Page />
      </div>
    </div>
  );
}
