// History / Lab ortak parçalar: sezon seçici, kapsam notu, işaretli sayı, etiket çipleri.
import { useLang } from "../../contexts/LanguageContext";
import { signed, coverageShare } from "../../lib/history";

/** Sezon açılır listesi; "" = en güncel türetilmiş sezon (sunucu varsayılanı). */
export function SeasonSelect({ value, onChange, seasons, allLabel, label }) {
  const { t } = useLang();
  return (
    <label><span>{label || t("hi.f.season")}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{allLabel || t("hi.f.latest")}</option>
        {seasons.map((s) => <option key={s} value={s}>{s}</option>)}
      </select>
    </label>
  );
}

/** Beşli/ikili verisi yalnız doğrulanmış maçlardan: kullanılan / toplam maç. */
export function CoverageNote({ coverage }) {
  const { t, fmtNumber } = useLang();
  if (!coverage || !(coverage.games > 0)) return null;
  const share = coverageShare(coverage);
  return (
    <p className="hi-note hi-cover">
      {t("hi.cover", { used: fmtNumber(coverage.used), games: fmtNumber(coverage.games), pct: fmtNumber(Math.round((share || 0) * 100)) })}
    </p>
  );
}

/** +/− renkli net rating / fark hücresi. */
export function Net({ value, digits = 1 }) {
  const cls = typeof value !== "number" ? "" : value > 0 ? "pos" : value < 0 ? "neg" : "";
  return <span className={`hi-net ${cls}`}>{signed(value, digits)}</span>;
}

/** Worth Watching / maç etiketleri (sunucu kodu → çeviri anahtarı). */
export function Tags({ tags }) {
  const { t } = useLang();
  if (!tags?.length) return null;
  return (
    <span className="hi-tags">
      {tags.map((k) => { const key = `hi.tag.${k}`; const v = t(key); return <i key={k}>{v === key ? k.replace(/_/g, " ") : v}</i>; })}
    </span>
  );
}

/** Basit sekme düğmesi grubu (ikili/üçlü, kısa/uzun…). */
export function Segmented({ value, options, onChange, label }) {
  return (
    <div className="hi-seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" className={value === o.value ? "on" : ""} aria-pressed={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}
