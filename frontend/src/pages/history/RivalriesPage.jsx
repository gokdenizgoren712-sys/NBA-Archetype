import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";

// Franchise çifti ayrıntısı: kafa kafaya, playoff serileri, son maçlar. Seri satırlarının anahtarları kısaltmadır (BOS: 4).
function Detail({ a, b }) {
  const { t, fmtNumber, fmtDate } = useLang();
  const r = useHistory(() => history.rivalry(a, b, { recent: 8 }), [a, b]);
  const d = r.data;
  return (
    <HistoryState loading={r.loading} error={r.error} noData={r.noData}>
      {d && (
        <section className="hi-card">
          <div className="ex-h"><span>{d.a} – {d.b}</span><em>{fmtDate(d.first_meeting)} → {fmtDate(d.last_meeting)}</em></div>
          <div className="hi-stats">
            <div><b>{fmtNumber(d.games)}</b><span>{t("hi.rv.games")}</span></div>
            <div><b>{d.wins?.[d.a]}–{d.wins?.[d.b]}</b><span>{t("hi.rv.record", { a: d.a, b: d.b })}</span></div>
            <div><b>{fmtNumber(d.avg_margin, { maximumFractionDigits: 1 })}</b><span>{t("hi.rv.margin", { a: d.a })}</span></div>
            <div><b>{d.longest_streak?.[d.a]} / {d.longest_streak?.[d.b]}</b><span>{t("hi.rv.streak", { a: d.a, b: d.b })}</span></div>
          </div>
          <div className="hi-grid2">
            <div>
              <h3 className="hi-sub">{t("hi.rv.series", { n: fmtNumber(d.playoff_games) })}</h3>
              {d.playoff_series?.length ? (
                <ul className="hi-games">
                  {d.playoff_series.map((s) => (
                    <li key={s.season}><span className="dt">{s.season}</span>
                      <span className="mt"><b>{d.a}</b> {s[d.a]} – {s[d.b]} <b>{d.b}</b></span>
                      <span className="mg">{s.winner ? t("hi.rv.won", { team: s.winner }) : "—"}</span></li>
                  ))}
                </ul>
              ) : <p className="ex-muted">{t("hi.rv.no_series")}</p>}
            </div>
            <div>
              <h3 className="hi-sub">{t("hi.rv.recent")}</h3>
              <ul className="hi-games">
                {(d.recent || []).slice().reverse().map((g) => (
                  <li key={g.game_id}><span className="dt">{fmtDate(g.date)}</span>
                    <span className="mt"><b>{g.home}</b> {g.home_pts} – {g.away_pts} <b>{g.away}</b></span><span /></li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      )}
    </HistoryState>
  );
}

export default function RivalriesPage() {
  const { t, fmtNumber } = useLang();
  const list = useHistory(() => history.rivalries({ limit: 20 }), []);
  const [pick, setPick] = useState(null);
  const [fa, setFa] = useState(""), [fb, setFb] = useState("");
  const rows = list.data?.rivalries || [];
  const sel = pick || (rows[0] ? [rows[0].a, rows[0].b] : null);
  const clean = (v) => v.replace(/[^A-Za-z]/g, "").toUpperCase();
  return (
    <HistoryState loading={list.loading} error={list.error} noData={list.noData}>
      <form className="hi-filters" onSubmit={(e) => { e.preventDefault(); if (fa.length >= 2 && fb.length >= 2) setPick([fa, fb]); }}>
        <label><span>{t("hi.rv.team_a")}</span><input value={fa} maxLength={4} onChange={(e) => setFa(clean(e.target.value))} /></label>
        <label><span>{t("hi.rv.team_b")}</span><input value={fb} maxLength={4} onChange={(e) => setFb(clean(e.target.value))} /></label>
        <button type="submit" className="pa-btn outline hi-go" disabled={fa.length < 2 || fb.length < 2}>{t("hi.rv.compare")}</button>
      </form>
      <section className="hi-card">
        <div className="ex-h"><span>{t("hi.rv.title")}</span><em>{t("hi.rv.hint")}</em></div>
        <ol className="hi-bars hi-rivals">
          {rows.map((r, i) => {
            const on = sel && ((sel[0] === r.a && sel[1] === r.b) || (sel[0] === r.b && sel[1] === r.a));
            return (
              <li key={`${r.a}-${r.b}`}>
                <button type="button" className={on ? "on" : ""} aria-pressed={on} onClick={() => setPick([r.a, r.b])}>
                  <span className="rk">{i + 1}</span><span className="nm">{r.a} – {r.b}</span>
                  <span className="vl">{r.wins[r.a]}–{r.wins[r.b]}</span>
                  <span className="vl">{t("hi.rv.n_series", { n: fmtNumber(r.playoff_series) })}</span>
                </button>
              </li>
            );
          })}
        </ol>
      </section>
      {sel && <Detail key={sel.join("-")} a={sel[0]} b={sel[1]} />}
    </HistoryState>
  );
}
