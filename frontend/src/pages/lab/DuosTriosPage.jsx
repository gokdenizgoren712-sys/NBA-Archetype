import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { CoverageNote, Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, Names, TeamInput } from "./labParts";

export default function DuosTriosPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f3");
  const [kind, setKind] = useState("duos");
  const [season, setSeason] = useState(""), [team, setTeam] = useState(""), [player, setPlayer] = useState("");
  const [minMin, setMinMin] = useState(200), [sort, setSort] = useState("net");
  const tm = useDebounced(team, 2), pq = useDebounced(player, 2);
  const r = useHistory(() => (kind === "duos" ? history.duos : history.trios)({ season, team: tm, player: pq, min_minutes: minMin, sort, limit: 25 }), [kind, season, tm, pq, minMin, sort]);
  const rows = r.data?.[kind] || [];
  return (
    <>
      <div className="hi-filters">
        <Segmented value={kind} onChange={(k) => { setKind(k); setMinMin(k === "duos" ? 200 : 100); }} label={t("lab.dt.kind")}
          options={[{ value: "duos", label: t("lab.dt.duos") }, { value: "trios", label: t("lab.dt.trios") }]} />
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
        <TeamInput value={team} onChange={setTeam} />
        <label><span>{t("lab.f.player")}</span><input value={player} onChange={(e) => setPlayer(e.target.value)} placeholder={t("hi.oo.player_ph")} maxLength={60} /></label>
        <MinutesInput value={minMin} onChange={setMinMin} />
        <label><span>{t("hi.f.sort")}</span>
          <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={[{ value: "net", label: t("lab.net") }, { value: "minutes", label: t("lab.minutes") }]} />
        </label>
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t(kind === "duos" ? "lab.dt.title_duos" : "lab.dt.title_trios", { season: r.data.season })}</span></div>
            <CoverageNote coverage={r.data.coverage} />
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.col.team")}</th><th>{t(kind === "duos" ? "lab.dt.duo" : "lab.dt.trio")}</th><th className="num">{t("lab.col.min")}</th><th className="num">{t("lab.col.net")}</th></tr></thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={`${x.team}-${x.group}`}>
                        <td><b>{x.team}</b></td><td className="wrap"><Names value={x.names} /></td>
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
