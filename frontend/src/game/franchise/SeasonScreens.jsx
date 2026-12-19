import { useMemo } from "react";
import { useLang } from "../../contexts/LanguageContext";
import GameCard from "../duel/GameCard";
import TeamBadge from "../duel/TeamBadge";
import { awardRows, standingsRows, blockSummary, progressPct, teamMap, bracketColumns, userSeries, TACTICS, TACTIC_KEYS, TACTIC_BEATS, ROUND_KEYS, agingRow, resultKey } from "./franchiseModel";

function TeamCell({ team, size = 22 }) {
  return team ? <span className="fr-team"><TeamBadge team={{ ...team, name: team.name }} size={size} /><b>{team.name}</b></span> : <span className="fr-team"><i>—</i></span>;
}

/** Sezon simü: "Sim 10 games" / "Sim to end", canlı W-L, 20 takımlık standings (kendi takım vurgulu), son bloktan kısa sonuç listesi. */
export function SeasonSim({ view, onSim, onSimAll, busy }) {
  const { t } = useLang();
  const rows = useMemo(() => standingsRows(view.standings), [view.standings]);
  const me = rows.find((r) => r.you);
  const names = useMemo(() => Object.fromEntries(Object.entries(teamMap(view)).map(([k, v]) => [k, v.name])), [view]);
  const blk = blockSummary(view.block, names);
  return (
    <section className="fr-sim" aria-label={t("fr_sim_title")}>
      <div className="fr-sim-head">
        <div className="fr-record" aria-live="polite"><span>{t("fr_record")}</span><b>{me?.w ?? 0}–{me?.l ?? 0}</b><small>#{me?.rank ?? "-"} · {view.day}/{view.games}</small></div>
        <div className="fr-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progressPct(view)} aria-label={t("fr_progress")}><i style={{ width: `${progressPct(view)}%` }} /></div>
        <div className="ax-actions">
          <button type="button" className="ax-btn fr-tap" disabled={busy || !!view.pending_decision} onClick={onSim}>{t("fr_sim10")}</button>
          <button type="button" className="ax-btn ghost fr-tap" disabled={busy || !!view.pending_decision} onClick={onSimAll}>{t("fr_sim_all")}</button>
        </div>
        {view.pending_decision ? <p className="ax-note" role="status">{t("fr_dc_wait")}</p> : view.decisions_left > 0 && <p className="ax-note">{t("fr_dc_left", { n: view.decisions_left })}</p>}
        {view.effects?.length > 0 && <p className="ax-note" role="status">{t("fr_effects", { list: view.effects.map((e) => e.kind).join(", ") })}</p>}
      </div>
      <div className="fr-sim-body">
        <table className="fr-standings" aria-label={t("fr_standings")}>
          <thead><tr><th>#</th><th>{t("fr_team")}</th><th>W</th><th>L</th><th>GB</th><th>{t("fr_rating")}</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.team} className={`${r.you ? "you" : ""}${r.line ? " cut" : ""}${r.playoff ? "" : " out"}`}>
                <td>{r.rank}</td><td><TeamCell team={r} /></td><td>{r.w}</td><td>{r.l}</td><td>{r.gb || "–"}</td><td>{r.rating}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <aside className="fr-results" aria-label={t("fr_last_games")}>
          <h3>{t("fr_last_games")} {view.block.length > 0 && <small>{blk.record}</small>}</h3>
          {view.block.length === 0 ? <p className="ax-note">{t("fr_no_games")}</p> : <ol>{blk.games.slice().reverse().map((g) => <li key={g.day} className={g.won ? "w" : "l"}><small>{g.day}</small> {g.line}</li>)}</ol>}
        </aside>
      </div>
    </section>
  );
}

/** Playoff: 16'lık ağaç, oyuncunun serisi başında taktik seçimi (4 taktik, "beats X" ipucu), seri sonucu. */
export function PlayoffView({ view, onTactic, busy }) {
  const { t } = useLang();
  const po = view.playoffs;
  const teams = useMemo(() => teamMap(view), [view]);
  const cols = useMemo(() => bracketColumns(po), [po]);
  const mine = useMemo(() => userSeries(po), [po]);
  if (!po) return null;
  const canPlay = view.phase === "playoffs" && po.user_in && !po.out;
  return (
    <section className="fr-playoffs" aria-label={t("fr_playoffs")}>
      {!po.user_in && <p className="ax-note" role="status">{t("fr_missed")}</p>}
      <div className="fr-bracket" role="group" aria-label={t("fr_bracket")}>
        {cols.map((c) => (
          <div key={c.round} className={`fr-col ${c.status}`}>
            <span className="ax-eyebrow">{ROUND_KEYS[c.round - 1] ? t(ROUND_KEYS[c.round - 1]) : `${t("duel_quarter")} ${c.round}`}</span>
            <div className="fr-series-list">
              {c.series.map((s, i) => (
                <div key={i} className={`fr-series${s.user || s.a === 0 || s.b === 0 ? " mine" : ""}`}>
                  {[s.a, s.b].map((id, k) => (
                    <div key={k} className={`fr-st${s.winner != null && s.winner === id ? " won" : ""}${s.winner != null && s.winner !== id && id != null ? " lost" : ""}${id === 0 ? " me" : ""}`}>
                      <span className="fr-seed">{po.seeds.indexOf(id) >= 0 ? po.seeds.indexOf(id) + 1 : ""}</span>
                      <span className="fr-nm">{id != null ? teams[id]?.short : "—"}</span>
                      <b>{s.wins ? s.wins[k] : ""}</b>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      {mine && (
        <div className={`fr-series-result ${mine.won ? "won" : "lost"}`} role="status">
          <b>{mine.won ? t("fr_series_won") : t("fr_series_lost")}</b> {teams[mine.opp]?.name} {mine.wins[0]}–{mine.wins[1]}
          <span className="fr-pips" aria-hidden="true">{mine.games.map((g, i) => <i key={i} className={g.won ? "w" : "l"} />)}</span>
        </div>
      )}
      {canPlay && (
        <div className="fr-tactics" role="group" aria-label={t("duel_tactic")}>
          <p className="ax-eyebrow">{t("fr_pick_tactic")} · {ROUND_KEYS[po.round - 1] ? t(ROUND_KEYS[po.round - 1]) : ""}</p>
          {TACTICS.map((k) => (
            <button key={k} type="button" disabled={busy} onClick={() => onTactic(k)} title={`${t(TACTIC_KEYS[k])} ${t("duel_beats")} ${t(TACTIC_KEYS[TACTIC_BEATS[k]])}`}>
              <b>{t(TACTIC_KEYS[k])}</b><small>{t("duel_beats")} {t(TACTIC_KEYS[TACTIC_BEATS[k]])}</small>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

/** Sezon sonu: yaşlanma önce/sonra (etiket: Real next season / Projected / Retired), sezon skoru, "Next season". */
export function SeasonEnd({ view, onNext, busy, last }) {
  const { t } = useLang();
  const h = view.history[view.history.length - 1];
  const rows = (view.season_end?.aging || []).map(agingRow);
  const awards = awardRows(view.season_end?.awards);
  return (
    <section className="fr-end" aria-label={t("fr_season_end")}>
      <div className="ax-result fr-summary">
        <p className="ax-eyebrow">{t("fr_season")} {h?.season}/{view.seasons}</p>
        <h2>{h ? t(resultKey(h)) : ""}</h2>
        <p className="ax-note">{h?.record[0]}–{h?.record[1]} · {t("fr_champion")}: {h?.champion_name} · +{h?.points} {t("fr_points")} · {t("fr_total")}: <b>{view.score}</b></p>
      </div>
      {awards && (
        <div className="fr-awards" aria-label={t("fr_aw_title")}>
          <h3>{t("fr_aw_title")}</h3>
          {awards.streak >= 1 && <p className="ax-note">{awards.dynasty ? t("fr_aw_dynasty", { n: awards.streak }) : t("fr_aw_streak", { n: awards.streak })}</p>}
          <div className="fr-aw-row">
            <div className="fr-aw-mvp"><p className="ax-eyebrow">{t("fr_aw_mvp")}</p>{awards.mvp && <GameCard card={awards.mvp} size="xs" />}{awards.mvpYou && <p className="ax-note" role="status">{t("fr_aw_mvp_you")}</p>}</div>
            <div className="fr-aw-all"><p className="ax-eyebrow">{t("fr_aw_all")}</p><div className="fr-row">{awards.allLeague.map((c) => <div key={c.id} className="fr-cell"><GameCard card={c} size="xs" /></div>)}</div>
              {awards.alYou > 0 && <p className="ax-note" role="status">{t("fr_aw_all_you", { n: awards.alYou })}</p>}</div>
          </div>
        </div>
      )}
      <h3>{t("fr_aging")}</h3>
      <ol className="fr-aging">
        {rows.map((r) => (
          <li key={r.before.id} className={`how-${r.how}`}>
            <div className="fr-before"><GameCard card={{ ...r.before, badges: [] }} size="xs" /></div>
            <span className="fr-arrow" aria-hidden="true">→</span>
            <div className="fr-after">{r.after ? <GameCard card={{ ...r.after, badges: [] }} size="xs" className="fr-flip-in" /> : <div className="fr-retired">{t("fr_retired_card")}</div>}</div>
            <div className="fr-aging-info">
              <b>{r.name}</b>
              <span className={`fr-chip ${r.how}`}>{t(`fr_aging_${r.how}`)}</span>
              {r.delta && <small>{t("gm.card.off")} {r.delta.off >= 0 ? "+" : ""}{r.delta.off} · {t("gm.card.def")} {r.delta.dfn >= 0 ? "+" : ""}{r.delta.dfn} · ${r.delta.salary >= 0 ? "+" : ""}{r.delta.salary}</small>}
            </div>
          </li>
        ))}
      </ol>
      <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={onNext}>{last ? t("fr_finish") : t("fr_next_season")}</button></div>
    </section>
  );
}
