import { useLang } from "../../contexts/LanguageContext";
import PaIcon from "./PaIcon";

const LANGS = [["en", "EN", "English"], ["tr", "TR", "Türkçe"]];

// Kalıcı dil düğmesi. Varsayılan: EN · TR segmenti (mobil menü). `bar`: üst çubuk —
// masaüstünde küre simgeli segment, mobilde tek kompakt düğme (🌐 + öteki dilin kodu).
export default function LangSwitch({ compact = false, bar = false }) {
  const { lang, setLang, t } = useLang();
  const seg = (
    <div className={`pa-sport pa-lang${compact ? " compact" : ""}${bar ? " pa-lang-seg" : ""}`} role="group" aria-label={t("shell.language")}>
      {bar && <PaIcon name="globe" size={16} color="var(--text-secondary)" />}
      {LANGS.map(([code, short, full]) => (
        <button key={code} type="button" lang={code} title={full} aria-label={full}
          aria-pressed={lang === code}
          className={`pa-sport-btn${lang === code ? " on" : ""}`}
          onClick={() => lang !== code && setLang(code)}>
          {short}
        </button>
      ))}
    </div>
  );
  if (!bar) return seg;
  const [oc, os, of] = LANGS.find(([c]) => c !== lang);
  return (
    <>
      {seg}
      <button type="button" lang={oc} className="pa-lang-one" title={of} aria-label={`${t("shell.language")}: ${of}`}
        onClick={() => setLang(oc)}>
        <PaIcon name="globe" size={16} color="var(--text-secondary)" /><span>{os}</span>
      </button>
    </>
  );
}
