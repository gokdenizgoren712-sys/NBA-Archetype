import { useLocation } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { useLang } from "../contexts/LanguageContext";
import ExploreContent from "./Explore";
import CompareContent from "./Compare";
import AffinityContent from "./Affinity";

const SEO_BY_TAB = {
  "/basketball/explore": {
    key: "map", id: "explore",
  },
  "/basketball/compare": {
    key: "compare", id: "compare",
  },
  "/basketball/affinity": {
    key: "affinity", id: "affinity",
  },
};

/* ── Explore / Compare / Affinity ────────────────────────────────────────
   Tek nav girişi, üç araç. Her biri kendi kanonik URL'sini korur; başlık +
   sekmeler (handoff 8a) her sekmenin içinde ExploreHeader ile çiziliyor,
   çünkü sağ taraftaki kontroller sekmeye özgü. */
export default function ExploreHub() {
  const { t } = useLang();
  const { pathname } = useLocation();
  const path = pathname.replace(/\/+$/, "");
  const active = SEO_BY_TAB[path] || SEO_BY_TAB["/basketball/explore"];

  return (
    <div className="h-full min-h-0">
      <SEO title={t(`hub.${active.id}.title`)} description={t(`hub.${active.id}.desc`)} path={path in SEO_BY_TAB ? path : "/basketball/explore"} />
      {active.key === "map" && <ExploreContent />}
      {active.key === "compare" && <CompareContent />}
      {active.key === "affinity" && <AffinityContent />}
    </div>
  );
}
