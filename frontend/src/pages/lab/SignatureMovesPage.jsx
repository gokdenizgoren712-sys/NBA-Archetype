import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { Net, SeasonSelect, Segmented } from "../history/parts";
import { Matches, PlayerSearch, SearchHint } from "./labParts";

const pct = (v) => (typeof v === "number" ? v * 100 : null);

function ByPlayer({ season }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const [q, setQ] = useState(""), [pid, setPid] = useState(null);
  const pq = useDebounced(q, 2);
  const r = useHistory(() => (pq || pid ? history.signatureMoves({ season, player: pid ? undefined : pq, person_id: pid || undefined, limit: 12 }) : Promise.resolve(null)), [season, pq, pid]);
  const d = r.data;
  return (
    <>
      <div className="hi-filters"><PlayerSearch value={q} onChange={(v) => { setQ(v); setPid(null); }} /></div>
      {!pq && !pid && <SearchHint idle />}
      {(pq || pid) && (
        <HistoryState loading={r.loading} error={r.error?.notFound ? null : r.error} noData={r.noData}>
          {r.error?.notFound && <SearchHint error={r.error} />}
          {d && (
            <section className="hi-card">
              <div className="ex-h"><span>{d.player}</span><em>{t("lab.sm.total", { n: fmtNumber(d.total_fga), season: d.season })}</em></div>
              <Matches matches={d.matches} current={d.person_id} onPick={setPid} />
              {d.moves?.length ? (
                <div className="hi-tablewrap">
                  <table className="hi-table">
                    <thead><tr><th>{t("lab.sm.move")}</th><th className="num">{t("lab.sm.fga")}</th><th>{t("lab.sm.share")}</th><th className="num">{t("lab.sm.fg")}</th><th className="num">{t("lab.sm.vs_league")}</th><th className="num">{t("lab.an.pts")}</th></tr></thead>
                    <tbody>
                      {d.moves.map((m) => (
                        <tr key={m.move}>
                          <td className="wrap"><b>{m.move}</b></td><td className="num">{fmtNumber(m.fga)}</td>
                          <td><span className="lab-bar"><i style={{ width: `${Math.max(3, m.share * 100)}%` }} /></span> <span className="lab-pct">{fmtPct(m.share)}</span></td>
                          <td className="num">{fmtPct(m.fg_pct)}</td>
                          <td className="num"><Net value={m.league_fg_pct != null ? pct(m.fg_pct - m.league_fg_pct) : null} /></td>
                          <td className="num">{fmtNumber(m.pts)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="ex-muted">{t("lab.empty")}</p>}
            </section>
          )}
        </HistoryState>
      )}
    </>
  );
}

function ByMove({ season }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const list = useHistory(() => history.signatureList({ season, min_fga: 50 }), [season]);
  const [move, setMove] = useState(""), [sort, setSort] = useState("fga");
  const moves = list.data?.moves || [];
  const cur = move || moves[0]?.move || "";
  const lead = useHistory(() => (cur ? history.signatureLeaders({ move: cur, season, sort, limit: 15 }) : Promise.resolve(null)), [cur, season, sort]);
  return (
    <HistoryState loading={list.loading} error={list.error} noData={list.noData}>
      <div className="hi-grid2">
        <section className="hi-card">
          <div className="ex-h"><span>{t("lab.sm.moves")}</span></div>
          <ol className="hi-bars">
            {moves.map((m) => (
              <li key={m.move}><button type="button" className={cur === m.move ? "on" : ""} aria-pressed={cur === m.move} onClick={() => setMove(m.move)} style={{ gridTemplateColumns: "1fr 56px 48px" }}>
                <span className="nm">{m.move}</span><span className="vl">{fmtNumber(m.fga)}</span><span className="vl">{fmtPct(m.fg_pct)}</span></button></li>
            ))}
          </ol>
        </section>
        <section className="hi-card">
          <div className="ex-h"><span>{t("lab.sm.leaders", { move: cur })}</span>
            <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={[{ value: "fga", label: t("lab.sm.fga") }, { value: "fg_pct", label: t("lab.sm.fg") }, { value: "pts", label: t("lab.an.pts") }]} /></div>
          <HistoryState loading={lead.loading} error={lead.error} noData={lead.noData}>
            {lead.data?.players?.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th className="num">{t("lab.sm.fga")}</th><th className="num">{t("lab.sm.fg")}</th><th className="num">{t("lab.an.pts")}</th></tr></thead>
                  <tbody>{lead.data.players.map((p, i) => (
                    <tr key={p.person_id}><td>{i + 1}</td><td><b>{p.player}</b></td><td className="num">{fmtNumber(p.fga)}</td><td className="num">{fmtPct(p.fg_pct)}</td><td className="num">{fmtNumber(p.pts)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("lab.empty")}</p>}
          </HistoryState>
        </section>
      </div>
    </HistoryState>
  );
}

export default function SignatureMovesPage() {
  const { t } = useLang();
  const seasons = useSeasons("f4");
  const [mode, setMode] = useState("player"), [season, setSeason] = useState("");
  return (
    <>
      <div className="hi-filters">
        <Segmented value={mode} onChange={setMode} label={t("lab.sm.mode")} options={[{ value: "player", label: t("lab.sm.by_player") }, { value: "move", label: t("lab.sm.by_move") }]} />
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
      </div>
      <p className="hi-note">{t("lab.sm.def")}</p>
      {mode === "player" ? <ByPlayer season={season} /> : <ByMove season={season} />}
    </>
  );
}
