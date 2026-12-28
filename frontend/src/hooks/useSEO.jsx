import { Helmet } from "react-helmet-async";
import { useLang } from "../contexts/LanguageContext";
import { contentLang } from "../i18n/coverage";

// Domain-agnostik: hangi origin'de servis edilirse o (Render/Railway/custom domain)
const BASE = typeof window !== "undefined" ? window.location.origin : "https://nba-archetype.onrender.com";
const OG_IMAGE = `${BASE}/og-image.png`;

export function SEO({ title, description, path = "", noindex = false }) {
  const fullTitle = title ? `${title} | Primary Arch` : "Primary Arch — Identify Every Player's True Role";
  const url = `${BASE}${path}`;
  const pathname = typeof window !== "undefined" ? window.location.pathname : "/";
  const { lang } = useLang();
  const ogLocale = contentLang(pathname, lang) === "tr" ? "tr_TR" : "en_US";   // dil tek URL'de seçildiği için hreflang yok; yalnız og:locale

  return (
    <Helmet>
      <title>{fullTitle}</title>
      {description && <meta name="description" content={description} />}
      {noindex && <meta name="robots" content="noindex" />}
      <link rel="canonical" href={url} />
      <meta property="og:title"       content={fullTitle} />
      <meta property="og:url"         content={url} />
      <meta property="og:locale"      content={ogLocale} />
      {description && <meta property="og:description" content={description} />}
      <meta property="og:image"       content={OG_IMAGE} />
      <meta name="twitter:title"      content={fullTitle} />
      {description && <meta name="twitter:description" content={description} />}
      <meta name="twitter:image"      content={OG_IMAGE} />
    </Helmet>
  );
}
