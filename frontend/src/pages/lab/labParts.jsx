// Lab ortak parçalar: takım kutusu, dakika kutusu, beşli adı, tablo kabuğu.
import { useLang } from "../../contexts/LanguageContext";
import { splitNames } from "../../lib/history";

// Takım kısaltması örneği (çevrilmez).
const TEAM_EXAMPLE = "LAL";

export function TeamInput({ value, onChange }) {
  const { t } = useLang();
  return (
    <label><span>{t("lab.f.team")}</span>
      <input value={value} maxLength={4} placeholder={TEAM_EXAMPLE} autoCapitalize="characters"
        onChange={(e) => onChange(e.target.value.replace(/[^A-Za-z]/g, "").toUpperCase())} />
    </label>
  );
}

export function MinutesInput({ value, onChange, label }) {
  const { t } = useLang();
  return (
    <label><span>{label || t("lab.f.min_minutes")}</span>
      <input inputMode="numeric" value={value} onChange={(e) => onChange(Number(e.target.value.replace(/\D/g, "").slice(0, 5)) || 0)} />
    </label>
  );
}

/** "A | B | C" → bölünebilir isim listesi. */
export function Names({ value }) {
  const names = splitNames(value);
  return <span className="lab-names">{names.map((n, i) => <span key={`${n}-${i}`}>{n}</span>)}</span>;
}
