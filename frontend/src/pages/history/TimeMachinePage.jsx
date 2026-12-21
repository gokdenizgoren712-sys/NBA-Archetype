import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, teamSeasonSpec } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { Segmented } from "./parts";

// Örnek takım kısaltması (çevrilmez).
const TEAM_PH = "CHI";
const EXAMPLE = { a: ["CHI", "1995-96"], b: ["GSW", "2015-16"] };

function Pick({ label, value, onChange, seasons, listId }) {
  const { t } = useLang();
  return (
    <fieldset className="hi-pick"><legend>{label}</legend>
      <label><span>{t("hi.col.team")}</span>
        <input value={value[0]} maxLength={4} placeholder={TEAM_PH} onChange={(e) => onChange([e.target.value.replace(/[^A-Za-z]/g, "").toUpperCase(), value[1]])} /></label>
      <label><span>{t("hi.f.season")}</span>
        <input value={value[1]} maxLength={7} placeholder="1995-96" list={listId} onChange={(e) => onChange([value[0], e.target.value.replace(/[^0-9-]/g, "")])} /></label>
      <datalist id={listId}>{seasons.map((s) => <option key={s} value={s} />)}</datalist>
    </fieldset>
  );
}

function Roster({ spec }) {
  const { t, fmtNumber } = useLang();
  const r = useHistory(() => history.tmTeam(spec, { limit: 10 }), [spec]);
  const d = r.data;
  return (
    <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
      {d && (
        <section className="hi-card">
          <div className="ex-h"><span>{d.franchise} {d.season}</span><em>{d.record.wins}–{d.record.losses}</em></div>
          <p className="hi-note">{t("hi.tm.elo", { end: fmtNumber(d.end_elo, { maximumFractionDigits: 0 }), peak: fmtNumber(d.peak_elo, { maximumFractionDigits: 0 }) })}</p>
          <div className="hi-tablewrap">
            <table className="hi-table">
              <thead><tr><th>{t("hi.col.player")}</th><th>{t("hi.col.archetype")}</th><th className="num">{t("hi.tm.mpg")}</th><th className="num">{t("hi.tm.pts")}</th><th className="num">{t("hi.tm.reb")}</th><th className="num">{t("hi.tm.ast")}</th></tr></thead>
              <tbody>{d.roster.map((p) => (
                <tr key={p.PLAYER_ID}><td><b>{p.player}</b></td><td>{p.archetype || "—"}</td>
                  <td className="num">{fmtNumber(p.mpg, { maximumFractionDigits: 1 })}</td><td className="num">{fmtNumber(p.pts_pg, { maximumFractionDigits: 1 })}</td>
                  <td className="num">{fmtNumber(p.reb_pg, { maximumFractionDigits: 1 })}</td><td className="num">{fmtNumber(p.ast_pg, { maximumFractionDigits: 1 })}</td></tr>
              ))}</tbody>
            </table>
          </div>
          {d.archetypes_available === false && <p className="hi-note">{t("hi.tm.no_arch")}</p>}
        </section>
      )}
    </HistoryState>
  );
}

function Bar({ label, p }) {
  const { fmtPct } = useLang();
  return (
    <div className="hi-prob"><span className="lb">{label}</span><span className="bar"><b style={{ width: `${Math.round(p * 100)}%` }} /></span><span className="vl">{fmtPct(p)}</span></div>
  );
}

export default function TimeMachinePage() {
  const { t } = useLang();
  const seasons = useSeasons("f1");
  const [a, setA] = useState(EXAMPLE.a), [b, setB] = useState(EXAMPLE.b);
  const [go, setGo] = useState({ a: teamSeasonSpec(...EXAMPLE.a), b: teamSeasonSpec(...EXAMPLE.b) });
  const [rating, setRating] = useState("peak"), [bestOf, setBestOf] = useState(7);
  const sa = teamSeasonSpec(...a), sb = teamSeasonSpec(...b);
  const m = useHistory(() => (go.a && go.b ? history.tmMatchup(go.a, go.b, { rating, best_of: bestOf }) : Promise.resolve(null)), [go.a, go.b, rating, bestOf]);
  const d = m.data;
  return (
    <>
      <p className="hi-note hi-fun">{t("hi.tm.fun")}</p>
      <form className="hi-filters hi-tm" onSubmit={(e) => { e.preventDefault(); if (sa && sb) setGo({ a: sa, b: sb }); }}>
        <Pick label={t("hi.tm.team_a")} value={a} onChange={setA} seasons={seasons} listId="tm-seasons-a" />
        <Pick label={t("hi.tm.team_b")} value={b} onChange={setB} seasons={seasons} listId="tm-seasons-b" />
        <label><span>{t("hi.tm.rating")}</span>
          <Segmented value={rating} onChange={setRating} label={t("hi.tm.rating")} options={[{ value: "peak", label: t("hi.tm.peak") }, { value: "end", label: t("hi.tm.end") }]} /></label>
        <label><span>{t("hi.tm.series")}</span>
          <select value={bestOf} onChange={(e) => setBestOf(Number(e.target.value))}>{[1, 3, 5, 7].map((n) => <option key={n} value={n}>{t("hi.tm.best_of", { n })}</option>)}</select></label>
        <button type="submit" className="pa-btn outline hi-go" disabled={!sa || !sb}>{t("hi.tm.run")}</button>
      </form>
      {(!sa || !sb) && <p className="hi-note">{t("hi.tm.format")}</p>}
      <HistoryState loading={m.loading} error={m.error} noData={m.noData}>
        {d && (
          <>
            <section className="hi-card">
              <div className="ex-h"><span>{d.a.franchise} {d.a.season} vs {d.b.franchise} {d.b.season}</span><em>{t("hi.tm.neutral")}</em></div>
              <Bar label={t("hi.tm.p_game", { team: d.a.franchise })} p={d.p_a_game} />
              <Bar label={t("hi.tm.p_series", { team: d.a.franchise, n: d.best_of })} p={d.p_a_series} />
              {d.cross_era && <p className="hi-note hi-era">{t("hi.tm.cross_era")}</p>}
            </section>
            <div className="hi-grid2 even"><Roster spec={`${d.a.franchise}:${d.a.season}`} /><Roster spec={`${d.b.franchise}:${d.b.season}`} /></div>
          </>
        )}
      </HistoryState>
    </>
  );
}
