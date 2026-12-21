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

/** Oyuncu arama kutusu: en az 2 harf; açıklama satırı çeviriyle. */
export function PlayerSearch({ value, onChange }) {
  const { t } = useLang();
  return (
    <label className="lab-search"><span>{t("lab.f.player")}</span>
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={t("lab.ps.ph")} maxLength={60} />
    </label>
  );
}

/** Oyuncu/hamle bulunamadı ya da henüz arama yok mesajı. */
export function SearchHint({ error, idle }) {
  const { t } = useLang();
  if (idle) return <p className="ex-muted">{t("lab.ps.idle")}</p>;
  if (error?.notFound) return <p className="ex-muted">{t("lab.ps.none")}</p>;
  return null;
}

/** Birden çok oyuncu eşleştiğinde seçilebilir çipler. */
export function Matches({ matches, current, onPick }) {
  const { t, fmtNumber } = useLang();
  if (!matches?.length) return null;
  return (
    <p className="hi-note lab-matches">{t("lab.ps.matches")}{" "}
      {matches.map((m) => (
        <button key={m.person_id} type="button" className={`hi-chip${m.person_id === current ? " on" : ""}`} onClick={() => onPick(m.person_id)}>
          #{m.person_id} · {t("lab.ps.fga", { n: fmtNumber(m.fga) })}
        </button>
      ))}
    </p>
  );
}
