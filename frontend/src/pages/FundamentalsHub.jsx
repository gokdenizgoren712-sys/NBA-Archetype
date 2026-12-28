import { useLocation } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { useLang } from "../contexts/LanguageContext";
import GlossaryContent from "./Glossary";
import AboutContent from "./About";

const SEO_BY_PATH = {
  "/basketball/glossary": {
    key: "glossary",
  },
  "/basketball/about": {
    key: "about",
  },
};

/* ── Glossary + About — tek nav girişi, iki kanonik URL ──────────────────
   Başlık + sekmeler (handoff 9b/17a) her içerikte ExploreHeader ile çiziliyor. */
export default function FundamentalsHub() {
  const { t } = useLang();
  const { pathname } = useLocation();
  const path = pathname.replace(/\/+$/, "");
  const active = SEO_BY_PATH[path] || SEO_BY_PATH["/basketball/glossary"];
  return (
    <div className="h-full min-h-0">
      <SEO title={t(`hub.${active.key}.title`)} description={t(`hub.${active.key}.desc`)} path={path in SEO_BY_PATH ? path : "/basketball/glossary"} />
      {active.key === "glossary" ? <GlossaryContent /> : <AboutContent />}
    </div>
  );
}
