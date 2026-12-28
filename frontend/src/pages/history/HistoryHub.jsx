import { useLocation } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import ExploreHeader from "../../components/explore/ExploreHeader";
import { EmptyState, ErrorState, SkeletonRows } from "../../components/states/States";
import EloPage from "./EloPage";
import ScorigamiPage from "./ScorigamiPage";
import MarginsPage from "./MarginsPage";
import OneOfOnePage from "./OneOfOnePage";
import WorthWatchingPage from "./WorthWatchingPage";
import { CraziestPage, HeartbreakPage } from "./GamesRankPage";
import BiggestShotsPage from "./BiggestShotsPage";
import ClosersPage from "./ClosersPage";
import ChampionsPage from "./ChampionsPage";
import RivalriesPage from "./RivalriesPage";
import MilestonesPage from "./MilestonesPage";
import RevengePage from "./RevengePage";
import HolidaysPage from "./HolidaysPage";
import TimeMachinePage from "./TimeMachinePage";
import "./history.css";

export const HISTORY_TABS = [
  { key: "elo", path: "/basketball/history/elo", label: "Elo" },
  { key: "scorigami", path: "/basketball/history/scorigami", label: "Scorigami" },
  { key: "margins", path: "/basketball/history/margins", label: "Margins" },
  { key: "one-of-one", path: "/basketball/history/one-of-one", label: "One of One" },
  { key: "worth-watching", path: "/basketball/history/worth-watching", label: "Worth Watching" },
  { key: "craziest", path: "/basketball/history/craziest", label: "Craziest" },
  { key: "heartbreak", path: "/basketball/history/heartbreak", label: "Heartbreak" },
  { key: "biggest-shots", path: "/basketball/history/biggest-shots", label: "Biggest Shots" },
  { key: "closers", path: "/basketball/history/closers", label: "Closers" },
  { key: "champions", path: "/basketball/history/champions", label: "Champions Elo" },
  { key: "rivalries", path: "/basketball/history/rivalries", label: "Rivalries" },
  { key: "milestones", path: "/basketball/history/milestones", label: "Milestones" },
  { key: "revenge", path: "/basketball/history/revenge", label: "Revenge" },
  { key: "holidays", path: "/basketball/history/holidays", label: "Holidays" },
  { key: "time-machine", path: "/basketball/history/time-machine", label: "Time Machine" },
];
// ExploreHeader başlığı İngilizce etiketten çevrilir (ex.t.history).
const HISTORY_TITLE = "History";
const PAGES = {
  elo: EloPage, scorigami: ScorigamiPage, margins: MarginsPage, "one-of-one": OneOfOnePage,
  "worth-watching": WorthWatchingPage, craziest: CraziestPage, heartbreak: HeartbreakPage,
  "biggest-shots": BiggestShotsPage, closers: ClosersPage, champions: ChampionsPage,
  rivalries: RivalriesPage, milestones: MilestonesPage, revenge: RevengePage,
  holidays: HolidaysPage, "time-machine": TimeMachinePage,
};

/** Yükleniyor / veri yok (türetme koşmadı) / hata durumlarının ortak sunumu. */
export function HistoryState({ loading, error, noData, onRetry, children }) {
  const { t } = useLang();
  if (loading) return <SkeletonRows count={6} />;
  if (noData) return <EmptyState eyebrow={t("hi.eyebrow")} title={t("hi.nodata.title")} body={t("hi.nodata.body")} />;
  if (error?.noSeason) return <EmptyState eyebrow={t("hi.eyebrow")} title={t("hi.noseason.title")} body={t("hi.noseason.body")} />;
  if (error) return <ErrorState title={t("hi.error.title")} body={error.message} code={error.status ? String(error.status) : undefined} onRetry={onRetry} />;
  return children;
}

/* ── History ──────────────────────────────────────────────────────────────
   Explore altında tek giriş, dört sayfa; her biri kendi URL'sini korur. */
export default function HistoryHub() {
  const { t, lang } = useLang();
  const { pathname } = useLocation();
  const key = pathname.replace(/\/+$/, "").split("/").pop();
  const active = HISTORY_TABS.find((x) => x.key === key) || HISTORY_TABS[0];
  const Page = PAGES[active.key];
  return (
    <div className="ex-page" lang={lang}>
      <SEO title={t(`hi.${active.key}.seo_title`)} description={t(`hi.${active.key}.seo_desc`)} path={active.path} />
      <div className="ex-inner hi">
        <ExploreHeader title={HISTORY_TITLE} tabs={HISTORY_TABS} active={active.key} />
        <p className="ex-muted hi-lede">{t(`hi.${active.key}.lede`)}</p>
        <Page />
      </div>
    </div>
  );
}
