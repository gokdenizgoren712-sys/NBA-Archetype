import { useState } from "react";
import { Link } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { useLang } from "../contexts/LanguageContext";
import { rich } from "../i18n/rich";
import "./methodology.css";

// /basketball/methodology (v3 L1): bölüm menüsü + düz okuma paneli.
// Metin yalnızca sistemin gerçekten yaptığı şeyleri anlatır (CLAUDE.md ve motor kodu); sayı uydurulmaz.
const SECTIONS = [
  ["archetypes", 2], ["ratings", 2], ["percentiles", 2], ["data", 2], ["limits", 2],
];

export default function Methodology() {
  const { t } = useLang();
  const [active, setActive] = useState(SECTIONS[0][0]);
  const go = (k) => { setActive(k); document.getElementById(`mt-${k}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  return (
    <div className="mt-page">
      <SEO title={t("meth.seo_title")} description={t("meth.seo_desc")} path="/basketball/methodology" />
      <header className="mt-head">
        <p className="pa-eyebrow">{t("meth.eyebrow")}</p>
        <h1 className="pa-h1">{t("meth.title")}</h1>
      </header>
      <div className="mt-grid">
        <nav className="mt-nav" aria-label={t("meth.on_page")}>
          <span className="pa-eyebrow">{t("meth.on_page")}</span>
          {SECTIONS.map(([k]) => (
            <button key={k} type="button" className={active === k ? "on" : ""} aria-current={active === k ? "true" : undefined} onClick={() => go(k)}>{t(`meth.s.${k}`)}</button>
          ))}
        </nav>
        <article className="mt-article pa-panel">
          {SECTIONS.map(([k, n]) => (
            <section key={k} id={`mt-${k}`}>
              <h2>{t(`meth.s.${k}`)}</h2>
              {Array.from({ length: n }, (_, i) => <p key={i}>{t(`meth.s.${k}.${i + 1}`)}</p>)}
            </section>
          ))}
          <p className="mt-more">{rich(t("meth.more"), { glossary: <Link to="/basketball/glossary">{t("meth.glossary_link")}</Link>, about: <Link to="/basketball/about">{t("meth.about_link")}</Link> })}</p>
        </article>
      </div>
    </div>
  );
}
