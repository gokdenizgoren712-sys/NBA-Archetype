import { useLang } from "../../contexts/LanguageContext";
import { StarIcon } from "../GameIcons";
import { seasonMap, runSummary, PHASE_KEY, resultKey } from "./franchiseModel";

/** Koşu haritası: 5 sezon zaman şeridi (masaüstü yatay, mobil dikey liste); her sezonda sonuç + puan. */
export function RunMap({ view, compact = false }) {
  const { t } = useLang();
  const m = seasonMap(view);
  return (
    <ol className={`fr-map${compact ? " compact" : ""}`} aria-label={t("fr_run_map")}>
      {m.map((s) => (
        <li key={s.season} className={`${s.status}${s.title ? " champ" : ""}`} aria-current={s.status === "current" ? "step" : undefined}>
          <span className="fr-node" aria-hidden="true">{s.title ? <StarIcon size={14} /> : s.season}</span>
          <div className="fr-map-text">
            <b>{t("fr_season")} {s.season}</b>
            {s.status === "done" && <small>{s.record[0]}–{s.record[1]} · {s.labelKey ? t(s.labelKey) : s.label} · +{s.points}</small>}
            {s.status === "current" && <small>{t(PHASE_KEY[view.phase])}</small>}
            {s.status === "future" && <small>—</small>}
          </div>
        </li>
      ))}
    </ol>
  );
}

/** Başlangıç: yeni koşu + devam eden koşu. */
export function StartScreen({ onNew, onResume, resume, busy, error }) {
  const { t } = useLang();
  return (
    <section className="ax-result fr-start" aria-label={t("fr_title")}>
      <p className="ax-eyebrow">{t("fr_eyebrow")}</p>
      <h2>{t("fr_start_h")}</h2>
      <p className="ax-note">{t("fr_start_sub")}</p>
      <div className="ax-actions">
        <button type="button" className="ax-btn" disabled={busy} onClick={onNew}>{t("fr_new_run")}</button>
        {resume && <button type="button" className="ax-btn ghost" disabled={busy} onClick={onResume}>{t("fr_continue")}{resume.label ? ` · ${resume.label}` : ""}</button>}
      </div>
      {error && <p className="duel-err" role="alert">{error}</p>}
    </section>
  );
}

/** Koşu sonu: toplam skor, sezon dökümü, tohum. */
export function RunEnd({ view, onNew }) {
  const { t } = useLang();
  const s = runSummary(view);
  return (
    <section className="ax-result fr-runend" aria-label={t("fr_run_complete")}>
      <p className="ax-eyebrow">{t("fr_run_complete")}</p>
      <div className="ax-score">{s.total}</div>
      <p className="ax-note">{s.titles} {s.titles === 1 ? t("fr_title_one") : t("fr_title_many")}</p>
      <table className="fr-table" aria-label={t("fr_breakdown")}>
        <thead><tr><th>{t("fr_season")}</th><th>{t("fr_record")}</th><th>{t("fr_result")}</th><th>{t("fr_points")}</th></tr></thead>
        <tbody>{s.rows.map((r) => <tr key={r.season} className={r.title ? "champ" : ""}><td>{r.season}</td><td>{r.record}</td><td>{r.labelKey ? t(r.labelKey) : r.label}</td><td>+{r.points}</td></tr>)}</tbody>
      </table>
      {view.seed && <p className="ax-note">{t("duel_seed")}: <code>{view.seed}</code></p>}
      <div className="ax-actions"><button type="button" className="ax-btn" onClick={onNew}>{t("fr_new_run")}</button></div>
    </section>
  );
}
