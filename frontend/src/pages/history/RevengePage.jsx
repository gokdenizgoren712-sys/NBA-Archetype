import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { SeasonSelect } from "./parts";

export default function RevengePage() {
  const { t, fmtNumber, fmtDate } = useLang();
  const seasons = useSeasons("f1");
  const [season, setSeason] = useState(""), [date, setDate] = useState(""), [first, setFirst] = useState(true);
  const r = useHistory(() => history.revenge({ season: date ? "" : season, date, first_only: first, limit: 30 }), [season, date, first]);
  const rows = r.data?.games || [];
  return (
    <>
      <div className="hi-filters">
        <SeasonSelect value={season} onChange={(v) => { setSeason(v); setDate(""); }} seasons={seasons} allLabel={t("hi.rg.latest_day")} />
        <label><span>{t("hi.ww.date")}</span><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
        <label className="hi-check"><input type="checkbox" checked={first} onChange={(e) => setFirst(e.target.checked)} /><span>{t("hi.rg.first_only")}</span></label>
      </div>
      <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
        {r.data && (
          <section className="hi-card">
            <div className="ex-h"><span>{date ? t("hi.rg.title_day", { d: fmtDate(date) }) : season ? t("hi.rg.title_season", { season }) : t("hi.rg.title_latest")}</span><em>{t("hi.rg.hint")}</em></div>
            {rows.length ? (
              <ol className="hi-rank">
                {rows.map((g, i) => (
                  <li key={`${g.game_id}-${g.person_id}`}>
                    <span className="rk">{i + 1}</span>
                    <span className="sc"><b>{fmtNumber(g.pts)}</b><i>{t("hi.rg.pts")}</i></span>
                    <span className="mt"><b>{g.player}</b><span>{t("hi.rg.vs", { team: g.team, former: g.former_team })}</span><em>{fmtDate(g.date)}{g.season_type === "Playoffs" ? ` · ${t("hi.rg.playoffs")}` : ""}</em></span>
                    <span className="hi-tags"><i>{fmtNumber(g.reb)} {t("hi.rg.reb")}</i><i>{fmtNumber(g.ast)} {t("hi.rg.ast")}</i></span>
                  </li>
                ))}
              </ol>
            ) : <p className="ex-muted">{t("hi.rg.none")}</p>}
          </section>
        )}
      </HistoryState>
    </>
  );
}
