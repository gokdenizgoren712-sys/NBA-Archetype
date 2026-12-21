import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { CoverageNote, Net, SeasonSelect } from "../history/parts";
import { Names, TeamInput } from "./labParts";

export default function ClosingLineupsPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f3");
  const [season, setSeason] = useState(""), [team, setTeam] = useState("");
  const tm = useDebounced(team, 2);
  const r = useHistory(() => history.closingLineups({ season, team: tm, limit: 25 }), [season, tm]);
  const rows = r.data?.lineups || [];
  return (
    <>
      <div className="hi-filters"><SeasonSelect value={season} onChange={setSeason} seasons={seasons} /><TeamInput value={team} onChange={setTeam} /></div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("lab.cl.title", { season: r.data.season })}</span><em>{t("lab.cl.hint")}</em></div>
            <CoverageNote coverage={r.data.coverage} />
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.col.team")}</th><th>{t("lab.col.lineup")}</th><th className="num">{t("lab.cl.closed")}</th><th className="num">{t("lab.col.games")}</th><th className="num">{t("lab.col.min")}</th><th className="num">{t("lab.col.net")}</th></tr></thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={`${x.team}-${x.players}`}>
                        <td><b>{x.team}</b></td><td className="wrap"><Names value={x.names} /></td>
                        <td className="num">{fmtNumber(x.closing_games)}</td><td className="num">{fmtNumber(x.games)}</td>
                        <td className="num">{fmtNumber(x.minutes, { maximumFractionDigits: 0 })}</td>
                        <td className="num"><Net value={x.net_rating} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("lab.empty")}</p>}
          </section>
        )}
      </HistoryState>
    </>
  );
}
