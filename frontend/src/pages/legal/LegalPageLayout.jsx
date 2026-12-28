import { Link, useLocation } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { TR_NOTE } from "./legalTr";
import "./legal.css";

// Yasal sayfaların ortak kabuğu (handoff 11f): solda 220px "Legal" menüsü,
// ortada 680px okuma sütunu (44px başlık, 22px bölüm başlıkları, 16px/1.75).
// 2026-08 (roadmap Faz 2.1): metinler TASLAK — hukuki inceleme yapılmadan
// yayına alınmamalı; SEO noindex + görünür uyarı bu yüzden duruyor. Gerçek
// metin onaylanınca: uyarı + `noindex` kaldırılır, sitemap.xml'e (api/main.py
// STATIC_ROUTES) eklenir.

export const LEGAL_NAV = [
  { to: "/privacy-policy", key: "lg.nav.privacy" },
  { to: "/terms-of-service", key: "lg.nav.terms" },
  { to: "/community-guidelines", key: "lg.nav.guidelines" },
  { to: "/contact", key: "lg.nav.contact" },
  { to: "/affiliate-disclosure", key: "lg.nav.affiliate" },
];

export default function LegalPageLayout({ title, description, path, children }) {
  const { pathname } = useLocation();
  const { t, lang } = useLang();
  return (
    <div className="lg-page">
      <SEO title={title} description={description} path={path} noindex />
      <div className="lg-grid">
        <nav className="lg-nav" aria-label={t("lg.aria")}>
          <span>{t("lg.eyebrow")}</span>
          {LEGAL_NAV.map(n => (
            <Link key={n.to} to={n.to} className={pathname === n.to ? "on" : ""} aria-current={pathname === n.to ? "page" : undefined}>{t(n.key)}</Link>
          ))}
        </nav>
        <article className="lg-article">
          <p className="pa-eyebrow">{t("lg.eyebrow")}</p>
          <h1>{title}</h1>
          <span className="lg-date">{t("lg.date")}</span>
          <p className="lg-draft">
            <b>{t("lg.draft_b")}</b>{t("lg.draft_t")}
          </p>
          {lang === "tr" && <p className="lg-trnote"><em>{TR_NOTE}</em></p>}
          {children}
        </article>
      </div>
    </div>
  );
}

export function Section({ heading, children }) {
  return (
    <section className="lg-sec">
      {heading && <h2>{heading}</h2>}
      {children}
    </section>
  );
}
