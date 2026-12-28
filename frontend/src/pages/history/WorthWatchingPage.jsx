import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { SeasonSelect, Tags } from "./parts";

// Sonucu açıklamayan puan (1–10): skor/kazanan hiç gösterilmez.
function Model() {
  const { t, fmtNumber } = useLang();
  const m = useHistory(() => history.wpModel(), []);
  const wf = m.data?.walk_forward || [];
  const last = wf.filter((r) => r.brier != null).slice(-1)[0];
  if (!m.data) return null;
  return (
    <section className="hi-card">
      <div className="ex-h"><span>{t("hi.ww.model")}</span></div>
      <p className="ex-muted">{t("hi.ww.model_body")}</p>
      <div className="hi-stats">
        <div><b>{fmtNumber(m.data.trained_games)}</b><span>{t("hi.ww.trained")}</span></div>
        {last && <div><b>{fmtNumber(last.brier, { maximumFractionDigits: 3 })}</b><span>{t("hi.ww.brier", { season: last.season })}</span></div>}
      </div>
    </section>
  );
}

export default function WorthWatchingPage() {
  const { t, fmtNumber, fmtDate } = useLang();
  const seasons = useSeasons("f2");
  const [season, setSeason] = useState(""), [date, setDate] = useState("");
  const r = useHistory(() => history.worthWatching({ season, date, limit: 30 }), [season, date]);
  const rows = r.data?.games || [];
  return (
    <>
      <div className="hi-filters">
        <SeasonSelect value={season} onChange={(v) => { setSeason(v); setDate(""); }} seasons={seasons} />
        <label><span>{t("hi.ww.date")}</span><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{date ? t("hi.ww.title_day", { d: fmtDate(date) }) : t("hi.ww.title_season")}</span><em>{t("hi.ww.nospoil")}</em></div>
            {rows.length ? (
              <ol className="hi-rank">
                {rows.map((g, i) => (
                  <li key={g.game_id}>
                    <span className="rk">{i + 1}</span>
                    <span className="sc" aria-label={t("hi.ww.score_aria", { n: fmtNumber(g.worth_watching, { maximumFractionDigits: 1 }) })}><b>{fmtNumber(g.worth_watching, { maximumFractionDigits: 1 })}</b><i>/10</i></span>
                    <span className="mt"><b>{g.away || "?"}</b> @ <b>{g.home || "?"}</b>{g.date && <em>{fmtDate(g.date)}</em>}</span>
                    <Tags tags={g.tags} />
                  </li>
                ))}
              </ol>
            ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
          </section>
        )}
      </HistoryState>
      <Model />
    </>
  );
}
