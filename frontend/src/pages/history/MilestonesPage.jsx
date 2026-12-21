import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";
import { Segmented } from "./parts";

const STATS = ["PTS", "REB", "AST", "STL", "BLK", "FG3M", "GP"];

export default function MilestonesPage() {
  const { t, fmtNumber } = useLang();
  const [mode, setMode] = useState("watch"), [stat, setStat] = useState("PTS"), [within, setWithin] = useState(40);
  const w = useHistory(() => (mode === "watch" ? history.milestonesWatch({ stat, within_games: within, limit: 25 }) : Promise.resolve(null)), [mode, stat, within]);
  const a = useHistory(() => (mode === "alltime" ? history.milestonesAllTime({ stat, limit: 25 }) : Promise.resolve(null)), [mode, stat]);
  const cur = mode === "watch" ? w : a;
  const rows = (mode === "watch" ? w.data?.players : a.data?.players) || [];
  return (
    <>
      <div className="hi-filters">
        <Segmented value={mode} onChange={setMode} label={t("hi.ms.mode")} options={[{ value: "watch", label: t("hi.ms.watch") }, { value: "alltime", label: t("hi.ms.alltime") }]} />
        <label><span>{t("hi.ms.stat")}</span>
          <select value={stat} onChange={(e) => setStat(e.target.value)}>{STATS.map((s) => <option key={s} value={s}>{t(`hi.ms.s.${s}`)}</option>)}</select>
        </label>
        {mode === "watch" && (
          <label><span>{t("hi.ms.within")}</span>
            <select value={within} onChange={(e) => setWithin(Number(e.target.value))}>{[10, 20, 40, 82, 164].map((n) => <option key={n} value={n}>{t("hi.ms.n_games", { n })}</option>)}</select>
          </label>
        )}
      </div>
      <p className="hi-note">{t(mode === "watch" ? "hi.ms.watch_note" : "hi.ms.alltime_note")}</p>
      <HistoryState loading={cur.loading} error={cur.error} noData={cur.noData}>
        <section className="hi-card">
          <div className="ex-h"><span>{t(mode === "watch" ? "hi.ms.watch_title" : "hi.ms.alltime_title", { stat: t(`hi.ms.s.${stat}`) })}</span></div>
          {rows.length ? (
            <div className="hi-tablewrap">
              {mode === "watch" ? (
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th>{t("hi.col.team")}</th><th className="num">{t("hi.ms.total")}</th><th className="num">{t("hi.ms.next")}</th><th className="num">{t("hi.ms.remaining")}</th><th className="num">{t("hi.ms.per_game")}</th><th className="num">{t("hi.ms.games_needed")}</th></tr></thead>
                  <tbody>
                    {rows.map((r, i) => (
                      <tr key={r.person_id}><td>{i + 1}</td><td><b>{r.player}</b></td><td>{r.team}</td>
                        <td className="num">{fmtNumber(r.total)}</td><td className="num">{fmtNumber(r.next_milestone)}</td>
                        <td className="num">{fmtNumber(r.remaining)}</td><td className="num">{fmtNumber(r.per_game, { maximumFractionDigits: 1 })}</td>
                        <td className="num"><b>{fmtNumber(r.games_needed)}</b></td></tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <table className="hi-table">
                  <thead><tr><th>#</th><th>{t("hi.col.player")}</th><th className="num">{t("hi.ms.total")}</th><th>{t("hi.ms.career")}</th><th>{t("hi.ms.status")}</th></tr></thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.person_id} className={r.active ? "top" : ""}><td>{r.rank}</td><td><b>{r.player}</b></td>
                        <td className="num">{fmtNumber(r.total)}</td><td>{r.first_season} – {r.last_season}</td>
                        <td>{r.active ? t("hi.ms.active") : t("hi.ms.retired")}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ) : <p className="ex-muted">{t("hi.ms.none")}</p>}
        </section>
      </HistoryState>
    </>
  );
}
