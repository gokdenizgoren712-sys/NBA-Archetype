import { useState } from "react";
import { Link } from "react-router-dom";
import { useLang } from "../../contexts/LanguageContext";
import { RUN_MODES, modeState, coachEffect, newRunBody } from "./franchiseModel";

/** Mod seçimi + Front Office (meta) + günlük koşu tablosu. Kilit/puan/öğeler sunucudan (meta); burada yalnız çizim + niyet. */
export default function ModeScreen({ meta, daily, board, onStart, onDaily, onUnlock, onResume, resume, busy, error, onLeague }) {
  const { t } = useLang();
  const [coach, setCoach] = useState("");
  const [scout4, setScout4] = useState(false);
  const owned = (k) => !!meta?.unlocks.includes(k);
  const coaches = meta?.coaches || [];
  // Açılışta tek dolu altın düğme: devam varsa o, yoksa açık olan ilk mod; ötekiler altın çerçeveli (.outline)
  const firstOpen = resume ? null : RUN_MODES.find((m) => { const st = modeState(m, meta); return !st.locked && !(m.id === "daily" && daily?.played); })?.id;
  const leagueFilled = !resume && !firstOpen;
  const picked = coaches.find((c) => c.id === coach);
  const eff = picked ? coachEffect(picked, meta.coach_shift) : null;
  const unlockRow = (key, labelKey) => meta && (
    <li key={key}>
      <span>{t(labelKey)}</span>
      {owned(key) ? <b className="fr-owned">{t("fr_fo_owned")}</b>
        : <button type="button" className="ax-btn ghost fr-tap" disabled={busy || meta.points < meta.catalog[key]} onClick={() => onUnlock(key)}>{t("fr_fo_buy", { n: meta.catalog[key] })}</button>}
    </li>
  );
  return (
    <section className="ax-result fr-start" aria-label={t("fr_title")}>
      <p className="ax-eyebrow">{t("fr_eyebrow")}</p>
      <h2>{t("fr_start_h")}</h2>
      <p className="ax-note">{t("fr_start_sub")}</p>
      {resume && <div className="ax-actions"><button type="button" className="ax-btn fr-tap" disabled={busy} onClick={onResume}>{t("fr_continue")}{resume.label ? ` · ${resume.label}` : ""}</button></div>}

      <p className="ax-eyebrow">{t("fr_mode_title")}</p>
      <ul className="fr-modes">
        {RUN_MODES.map((m) => {
          const st = modeState(m, meta);
          const isDaily = m.id === "daily";
          return (
            <li key={m.id} className={`fr-mode${st.locked ? " locked" : ""}`}>
              <b>{t(m.labelKey)}</b>
              <small>{t(m.subKey)}</small>
              <small>{t("fr_mode_seasons", { n: m.seasons })}</small>
              {isDaily && daily?.played && <small role="status">{t("fr_daily_played", { score: daily.played.score, rank: daily.played.rank, total: daily.played.total })}</small>}
              {isDaily && !daily?.played && <small>{t("fr_daily_one")}</small>}
              {st.locked && st.reason === "signin" && <small className="fr-lock"><Link to="/login">{t("fr_mode_signin")}</Link></small>}
              {st.locked && st.reason === "points" && (
                <button type="button" className="ax-btn ghost fr-tap" disabled={busy || !st.affordable} onClick={() => onUnlock(m.lock)}>{st.affordable ? t("fr_mode_unlock", { n: st.cost }) : t("fr_mode_need", { n: st.cost })}</button>
              )}
              {!st.locked && (
                <button type="button" className={`ax-btn fr-tap${m.id === firstOpen ? "" : " outline"}`} disabled={busy || (isDaily && !!daily?.played)} onClick={() => (isDaily ? onDaily() : onStart(newRunBody(m.id, { coach, scout4 }, meta)))}>
                  {isDaily && daily?.started ? t("fr_daily_resume") : t("fr_mode_start")}
                </button>
              )}
            </li>
          );
        })}
      </ul>

      <ul className="fr-modes"><li className="fr-mode"><b>{t("fr_lg_mode")}</b><small>{t("fr_lg_mode_sub")}</small><small>{t("fr_mode_seasons", { n: 5 })}</small>
        <button type="button" className={`ax-btn fr-tap${leagueFilled ? "" : " outline"}`} disabled={busy} onClick={onLeague}>{t("fr_mode_start")}</button></li></ul>

      {meta && (
        <div className="fr-fo" aria-label={t("fr_fo_title")}>
          <p className="ax-eyebrow">{t("fr_fo_title")} · {t("fr_fo_points", { n: meta.points })}</p>
          <p className="ax-note">{t("fr_fo_sub")}</p>
          <ul className="fr-unlocks">
            {unlockRow("coach", "fr_fo_unlock_coach")}
            {unlockRow("scout4", "fr_fo_unlock_scout4")}
          </ul>
          {owned("coach") && (
            <label className="fr-field">{t("fr_fo_coach")}
              <select value={coach} onChange={(e) => setCoach(e.target.value)}>
                <option value="">{t("fr_fo_coach_none")}</option>
                {coaches.map((c) => <option key={c.id} value={c.id}>{c.name}{c.tag ? ` · ${c.tag}` : ""}</option>)}
              </select>
              {eff && <small>{t(eff.key, eff.p)}</small>}
            </label>
          )}
          {owned("scout4") && <label className="fr-check"><input type="checkbox" checked={scout4} onChange={(e) => setScout4(e.target.checked)} /> {t("fr_fo_scout4")}</label>}
        </div>
      )}

      <div className="duel-rk-board">
        <p className="ax-eyebrow">{t("fr_daily_board")}</p>
        {!board || board.entries.length === 0 ? <p className="ax-note">{t("fr_daily_empty")}</p> : (
          <ol>{board.entries.map((e) => <li key={e.rank}><span>#{e.rank}</span><b>{e.name}</b><i>{e.score}</i></li>)}</ol>
        )}
      </div>
      {error && <p className="duel-err" role="alert">{error}</p>}
    </section>
  );
}
