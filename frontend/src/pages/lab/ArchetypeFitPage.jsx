import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { archKey, history } from "../../lib/history";
import { useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { Net, SeasonSelect, Segmented } from "../history/parts";
import { MinutesInput } from "./labParts";

export default function ArchetypeFitPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f3_archetypes");
  const [kind, setKind] = useState("duo");
  const [from, setFrom] = useState(""), [to, setTo] = useState(""), [minPoss, setMinPoss] = useState(2000);
  const r = useHistory(() => history.archetypeFit({ kind, from_season: from, to_season: to, min_poss: minPoss }), [kind, from, to, minPoss]);
  const d = r.data;
  const rows = (kind === "duo" ? d?.pairs : d?.trios) || [];
  const rho = d?.rank_correlation_with_hand_matrix;
  return (
    <>
      <div className="hi-filters">
        <Segmented value={kind} onChange={setKind} label={t("lab.af.kind")} options={[{ value: "duo", label: t("lab.af.duo") }, { value: "trio", label: t("lab.af.trio") }]} />
        <SeasonSelect value={from} onChange={setFrom} seasons={seasons} allLabel={t("lab.af.earliest")} label={t("lab.af.from")} />
        <label><span>{t("lab.af.to")}</span>
          <select value={to} onChange={(e) => setTo(e.target.value)}>
            <option value="">{t("lab.af.latest")}</option>
            {seasons.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <MinutesInput value={minPoss} onChange={setMinPoss} label={t("lab.af.min_poss")} />
      </div>
      <p className="hi-note">{t("lab.af.def")}</p>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {d && (
          <>
            <div className="hi-stats">
              <div><b>{fmtNumber(d.seasons?.length || 0)}</b><span>{t("lab.af.seasons")}</span></div>
              {kind === "duo" && rho != null && <div><b>{fmtNumber(rho, { maximumFractionDigits: 2 })}</b><span>{t("lab.af.rho")}</span></div>}
            </div>
            <section className="hi-card">
              <div className="ex-h"><span>{t(kind === "duo" ? "lab.af.title_duo" : "lab.af.title_trio")}</span></div>
              {rows.length ? (
                <div className="hi-tablewrap">
                  <table className="hi-table">
                    <thead><tr><th>#</th><th>{t("lab.af.combo")}</th><th className="num">{t("lab.af.net")}</th><th className="num">{t("lab.af.raw")}</th><th className="num">{t("lab.af.poss")}</th>{kind === "duo" && <th className="num">{t("lab.af.hand")}</th>}</tr></thead>
                    <tbody>
                      {rows.map((x, i) => (
                        <tr key={x.key}>
                          <td>{i + 1}</td><td className="wrap"><b>{archKey(x.key)}</b></td>
                          <td className="num"><Net value={x.net_rating} /></td><td className="num"><Net value={x.raw_net} /></td>
                          <td className="num">{fmtNumber(x.poss, { maximumFractionDigits: 0 })}</td>
                          {kind === "duo" && <td className="num">{x.hand_affinity != null ? fmtNumber(x.hand_affinity, { maximumFractionDigits: 2 }) : "—"}</td>}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="ex-muted">{t("lab.empty")}</p>}
            </section>
          </>
        )}
      </HistoryState>
    </>
  );
}
