import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { DICTS } from "../i18n/index.js";
import {
  LANGS, detectLang, localeOf, translate, translatePlural, translateLabel,
  fmtNumber as fmtNumberCore, fmtPct as fmtPctCore, fmtDate as fmtDateCore,
} from "../i18n/core.js";

// Dil: kayıtlı seçim > tarayıcı dili (tr*) > EN. Seçim yalnız kullanıcı değiştirince
// kaydedilir (otomatik algı localStorage'a yazılmaz). Çekirdek mantık i18n/core.js'te.
const KEY = "nba_lang";
const warned = new Set();
const warnMissing = (k) => {
  if (import.meta.env?.DEV && !warned.has(k)) { warned.add(k); console.warn(`[i18n] eksik anahtar: ${k}`); }
};

function build(lang, setLang) {
  const locale = localeOf(lang);
  return {
    lang, locale, setLang,
    toggle: () => setLang(lang === "tr" ? "en" : "tr"),
    t: (key, vars) => translate(DICTS, lang, key, vars, warnMissing),
    tp: (key, n, vars) => translatePlural(DICTS, lang, key, n, vars, warnMissing),
    tl: (label) => translateLabel(DICTS, lang, label),           // menü/breadcrumb etiketi
    fmtNumber: (n, opts) => fmtNumberCore(lang, n, opts),
    fmtPct: (p, digits) => fmtPctCore(lang, p, digits),
    fmtDate: (d, opts) => fmtDateCore(lang, d, opts),
  };
}

// Provider dışında (ör. test, izole render) çökmesin: İngilizce, seçim kaydetmeyen varsayılan.
const FALLBACK = build("en", () => {});
const LanguageContext = createContext(FALLBACK);

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    let stored = null;
    try { stored = localStorage.getItem(KEY); } catch { /* gizli mod */ }
    return detectLang(stored, typeof navigator !== "undefined" ? navigator.language : "");
  });

  const setLang = useCallback((next) => {
    if (!LANGS.includes(next)) return;
    try { localStorage.setItem(KEY, next); } catch { /* gizli mod */ }
    setLangState(next);
  }, []);

  useEffect(() => { document.documentElement.lang = lang; }, [lang]);

  const value = useMemo(() => build(lang, setLang), [lang, setLang]);
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLang() {
  return useContext(LanguageContext);
}
