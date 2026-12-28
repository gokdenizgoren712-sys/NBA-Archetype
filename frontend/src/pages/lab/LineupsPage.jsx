import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { CoverageNote, Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, Names, TeamInput } from "./labParts";

export default function LineupsPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f3");
  const [season, setSeason] = useState(""), [team, setTeam] = useState(""), [minMin, setMinMin] = useState(50);
  const [clutch, setClutch] = useState(false), [sort, setSort] = useState("net");
  const tm = useDebounced(team, 2);
  const r = useHistory(() => history.lineups({ season, team: tm, min_minutes: minMin, clutch: clutch || undefined, sort, limit: 25 }), [season, tm, minMin, clutch, sort]);
  const rows = r.data?.lineups || [];
  return (
    <>
      <div className="hi-filters">
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
        <TeamInput value={team} onChange={setTeam} />
        <MinutesInput value={minMin} onChange={setMinMin} />
        <label><span>{t("hi.f.sort")}</span>
          <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={[{ value: "net", label: t("lab.net") }, { value: "minutes", label: t("lab.minutes") }]} />
        </label>
        <label className="hi-check"><input type="checkbox" checked={clutch} onChange={(e) => setClutch(e.target.checked)} /><span>{t("lab.lu.clutch")}</span></label>
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t(clutch ? "lab.lu.title_clutch" : "lab.lu.title", { season: r.data.season })}</span></div>
            <CoverageNote coverage={r.data.coverage} />
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.col.team")}</th><th>{t("lab.col.lineup")}</th><th className="num">{t("lab.col.games")}</th><th className="num">{t("lab.col.min")}</th><th className="num">{t("lab.col.net")}</th></tr></thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={`${x.team}-${x.players}`}>
                        <td><b>{x.team}</b></td><td className="wrap"><Names value={x.names} /></td>
                        <td className="num">{fmtNumber(x.games)}</td><td className="num">{fmtNumber(x.minutes, { maximumFractionDigits: 0 })}</td>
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
