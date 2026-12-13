import { useLang } from "../../contexts/LanguageContext";

// Kalıcı EN · TR düğmesi (kenar çubuğu alt şeridi + mobil menü). Bölüm anahtarıyla aynı
// segment görünümü; çubuk daralınca iki düğme alt alta (compact).
export default function LangSwitch({ compact = false }) {
  const { lang, setLang, t } = useLang();
  return (
    <div className={`pa-sport pa-lang${compact ? " compact" : ""}`} role="group" aria-label={t("shell.language")}>
      {[["en", "EN", "English"], ["tr", "TR", "Türkçe"]].map(([code, short, full]) => (
        <button key={code} type="button" lang={code} title={full} aria-label={full}
          aria-pressed={lang === code}
          className={`pa-sport-btn${lang === code ? " on" : ""}`}
          onClick={() => lang !== code && setLang(code)}>
          {short}
        </button>
      ))}
    </div>
  );
}
