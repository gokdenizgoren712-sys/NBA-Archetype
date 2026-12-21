import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { CoverageNote, Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput, TeamInput } from "./labParts";

const ARCHS = Object.keys(ARCHETYPE_COLOR);

export default function OnOffPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f3");
  const [season, setSeason] = useState(""), [team, setTeam] = useState(""), [arch, setArch] = useState("");
  const [minMin, setMinMin] = useState(300), [sort, setSort] = useState("on_off");
  const tm = useDebounced(team, 2);
  const r = useHistory(() => history.onOff({ season, team: tm, archetype: arch, min_minutes: minMin, sort, limit: 25 }), [season, tm, arch, minMin, sort]);
  const rows = r.data?.players || [];
  return (
    <>
      <div className="hi-filters">
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
        <TeamInput value={team} onChange={setTeam} />
        <label><span>{t("hi.col.archetype")}</span>
          <select value={arch} onChange={(e) => setArch(e.target.value)}>
            <option value="">{t("lab.f.any")}</option>
            {ARCHS.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <MinutesInput value={minMin} onChange={setMinMin} label={t("lab.oo.min_on")} />
        <label><span>{t("hi.f.sort")}</span>
          <Segmented value={sort} onChange={setSort} label={t("hi.f.sort")} options={[{ value: "on_off", label: t("lab.oo.sort_diff") }, { value: "on_net", label: t("lab.oo.sort_on") }]} />
        </label>
      </div>
      <p className="hi-note">{t("lab.oo.def")}</p>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("lab.oo.title", { season: r.data.season })}</span></div>
            <CoverageNote coverage={r.data.coverage} />
            {rows.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>{t("hi.col.player")}</th><th>{t("hi.col.team")}</th><th>{t("hi.col.archetype")}</th><th className="num">{t("lab.oo.on_min")}</th><th className="num">{t("lab.oo.on")}</th><th className="num">{t("lab.oo.off")}</th><th className="num">{t("lab.oo.diff")}</th></tr></thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={`${x.person_id}-${x.team}`}>
                        <td><b>{x.name}</b></td><td>{x.team}</td><td>{x.archetype || "—"}</td>
                        <td className="num">{fmtNumber(x.on_minutes, { maximumFractionDigits: 0 })}</td>
                        <td className="num"><Net value={x.on_net} /></td><td className="num"><Net value={x.off_net} /></td>
                        <td className="num"><Net value={x.on_off} /></td>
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
