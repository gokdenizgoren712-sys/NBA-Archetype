import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory, useSeasons } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { SeasonSelect } from "./parts";

const HOLIDAYS = ["christmas", "thanksgiving", "mlk", "new_year", "opening_night"];

export default function HolidaysPage() {
  const { t, fmtNumber, fmtPct, fmtDate } = useLang();
  const seasons = useSeasons("f1");
  const [holiday, setHoliday] = useState("christmas"), [season, setSeason] = useState(""), [minG, setMinG] = useState(5);
  const idx = useHistory(() => history.holidays(), []);
  const games = useHistory(() => history.holidayGames(holiday, { season, limit: 30 }), [holiday, season]);
  const recs = useHistory(() => history.holidayRecords(holiday, { min_games: minG || 1, limit: 30 }), [holiday, minG]);
  const counts = Object.fromEntries((idx.data?.holidays || []).map((h) => [h.holiday, h.games]));
  return (
    <>
      <div className="hi-filters hi-pills" role="group" aria-label={t("hi.hd.pick")}>
        {HOLIDAYS.map((h) => (
          <button key={h} type="button" className={`hi-chip${holiday === h ? " on" : ""}`} aria-pressed={holiday === h} onClick={() => setHoliday(h)}>
            {t(`hi.hd.${h}`)}{counts[h] != null ? ` · ${fmtNumber(counts[h])}` : ""}
          </button>
        ))}
      </div>
      <div className="hi-grid2">
        <section className="hi-card">
          <div className="ex-h"><span>{t("hi.hd.games", { holiday: t(`hi.hd.${holiday}`) })}</span></div>
          <div className="hi-filters"><SeasonSelect value={season} onChange={setSeason} seasons={seasons} allLabel={t("hi.hd.all_seasons")} /></div>
          <HistoryState loading={games.loading} error={games.error} noData={games.noData}>
            {games.data?.games?.length ? (
              <ul className="hi-games">
                {games.data.games.map((g) => (
                  <li key={g.game_id}><span className="dt">{fmtDate(g.date)}</span>
                    <span className="mt"><b>{g.away}</b> {g.away_pts} – {g.home_pts} <b>{g.home}</b></span>
                    <span className="mg">{t("hi.hd.won", { team: g.winner })}</span></li>
                ))}
              </ul>
            ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
          </HistoryState>
        </section>
        <section className="hi-card">
          <div className="ex-h"><span>{t("hi.hd.records")}</span><em>{t("hi.hd.records_hint")}</em></div>
          <div className="hi-filters"><label><span>{t("hi.hd.min_games")}</span><input inputMode="numeric" value={minG} onChange={(e) => setMinG(Number(e.target.value.replace(/\D/g, "").slice(0, 3)) || 0)} /></label></div>
          <HistoryState loading={recs.loading} error={recs.error} noData={recs.noData}>
            {recs.data?.records?.length ? (
              <div className="hi-tablewrap">
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.team")}</th><th className="num">{t("hi.hd.record")}</th><th className="num">{t("hi.hd.pct")}</th></tr></thead>
                  <tbody>{recs.data.records.map((r, i) => (
                    <tr key={r.franchise}><td>{i + 1}</td><td><b>{r.franchise}</b></td><td className="num">{r.wins}–{r.losses}</td><td className="num">{fmtPct(r.win_pct, 1)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p className="ex-muted">{t("hi.empty_list")}</p>}
          </HistoryState>
        </section>
      </div>
    </>
  );
}
