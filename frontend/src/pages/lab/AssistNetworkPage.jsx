import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, shareColor } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { CoverageNote, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, PlayerSearch, TeamInput } from "./labParts";

// Arketip ağı: satır = pasör arketipi, sütun = bitirici arketipi, hücre = pasörün asistlerinin payı.
function Matrix({ pairs }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const rows = [...new Set(pairs.map((p) => p.passer_arch))].sort();
  const cols = [...new Set(pairs.map((p) => p.scorer_arch))].sort();
  const at = new Map(pairs.map((p) => [`${p.passer_arch}|${p.scorer_arch}`, p]));
  return (
    <div className="hi-tablewrap">
      <table className="hi-table lab-matrix">
        <caption className="lab-cap">{t("lab.an.matrix_caption")}</caption>
        <thead><tr><th>{t("lab.an.passer")} ↓ / {t("lab.an.scorer")} →</th>{cols.map((c) => <th key={c} className="num">{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r}><td><b>{r}</b></td>
              {cols.map((c) => {
                const p = at.get(`${r}|${c}`);
                return <td key={c} className="num lab-cell" style={{ background: shareColor(p?.share_of_passer) }} title={p ? t("lab.an.cell", { ast: fmtNumber(p.ast), pts: fmtNumber(p.pts) }) : undefined}>{p ? fmtPct(p.share_of_passer) : "—"}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AssistNetworkPage() {
  const { t, fmtNumber } = useLang();
  const [view, setView] = useState("players"), [season, setSeason] = useState("");
  const seasons = useSeasons(view === "archetypes" ? "f4_archetypes" : "f4");
  const [team, setTeam] = useState(""), [player, setPlayer] = useState(""), [minAst, setMinAst] = useState(20);
  const tm = useDebounced(team, 2), pq = useDebounced(player, 2);
  const pl = useHistory(() => (view === "players" ? history.assistNetwork({ season, team: tm, player: pq, min_ast: minAst || 1, limit: 30 }) : Promise.resolve(null)), [view, season, tm, pq, minAst]);
  const ar = useHistory(() => (view === "archetypes" ? history.assistArchetypes({ season, min_ast: minAst }) : Promise.resolve(null)), [view, season, minAst]);
  const cur = view === "players" ? pl : ar;
  const edges = pl.data?.edges || [];
  const pairs = ar.data?.pairs || [];
  const max = Math.max(1, ...edges.map((e) => e.ast));
  return (
    <>
      <div className="hi-filters">
        <Segmented value={view} onChange={setView} label={t("lab.an.view")} options={[{ value: "players", label: t("lab.an.players") }, { value: "archetypes", label: t("lab.an.archetypes") }]} />
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
        {view === "players" && <><TeamInput value={team} onChange={setTeam} /><PlayerSearch value={player} onChange={setPlayer} /></>}
        <MinutesInput value={minAst} onChange={setMinAst} label={t("lab.an.min_ast")} />
      </div>
      <p className="hi-note">{t(view === "players" ? "lab.an.def_players" : "lab.an.def_arch")}</p>
      <HistoryState loading={cur.loading} error={cur.error} noData={cur.noData}>
        {view === "players" && pl.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("lab.an.title", { season: pl.data.season })}</span></div>
            <CoverageNote coverage={pl.data.coverage} />
            {edges.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.col.team")}</th><th>{t("lab.an.passer")}</th><th>{t("lab.an.scorer")}</th><th className="num">{t("lab.an.ast")}</th><th>{t("lab.an.bar")}</th><th className="num">{t("lab.an.pts")}</th><th className="num">{t("lab.col.games")}</th></tr></thead>
                  <tbody>
                    {edges.map((e) => (
                      <tr key={`${e.passer_id}-${e.scorer_id}`}>
                        <td><b>{e.team}</b></td><td>{e.passer}</td><td>{e.scorer}</td>
                        <td className="num"><b>{fmtNumber(e.ast)}</b></td>
                        <td><span className="lab-bar"><i style={{ width: `${Math.max(4, (e.ast / max) * 100)}%` }} /></span></td>
                        <td className="num">{fmtNumber(e.pts)}</td><td className="num">{fmtNumber(e.games)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("lab.empty")}</p>}
          </section>
        )}
        {view === "archetypes" && ar.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("lab.an.title_arch", { season: ar.data.season })}</span></div>
            {ar.data.archetypes_available === false || !pairs.length ? <p className="ex-muted">{t("lab.an.no_arch")}</p> : <Matrix pairs={pairs} />}
          </section>
        )}
      </HistoryState>
    </>
  );
}
