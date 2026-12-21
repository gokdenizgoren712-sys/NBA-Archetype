import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { clockLabel, history, periodLabel, signed, wpPts } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { Net, SeasonSelect } from "./parts";

export default function BiggestShotsPage() {
  const { t, fmtNumber } = useLang();
  const seasons = useSeasons("f2");
  const [season, setSeason] = useState("");
  const r = useHistory(() => history.biggestShots({ season, limit: 25 }), [season]);
  const shots = r.data?.shots || [];
  return (
    <>
      <div className="hi-filters"><SeasonSelect value={season} onChange={setSeason} seasons={seasons} /></div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{t("hi.bs.title", { season: r.data.season })}</span><em>{t("hi.bs.hint")}</em></div>
            {shots.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th>{t("hi.bs.play")}</th><th>{t("hi.bs.when")}</th><th className="num">{t("hi.bs.margin")}</th><th className="num">{t("hi.bs.wpa")}</th></tr></thead>
                  <tbody>
                    {shots.map((s, i) => (
                      <tr key={`${s.game_id}-${s.period}-${s.clock_left}-${i}`}>
                        <td>{i + 1}</td>
                        <td><b>{s.player || "—"}</b></td>
                        <td className="wrap">{s.description || "—"}</td>
                        <td>{periodLabel(s.period)} {clockLabel(s.clock_left)}</td>
                        <td className="num">{signed(s.margin_before, 0)}</td>
                        <td className="num"><Net value={wpPts(s.wpa)} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
            <p className="hi-note">{t("hi.bs.note", { n: fmtNumber(shots.length) })}</p>
          </section>
        )}
      </HistoryState>
    </>
  );
}
