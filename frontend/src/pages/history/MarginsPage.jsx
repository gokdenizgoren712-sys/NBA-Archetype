import { useEffect, useState } from "react";
import { api } from "../../api";
import { useLang } from "../../contexts/LanguageContext";
import { bucketMargins, history } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";

const W = 640, H = 220, PAD = { l: 8, r: 8, t: 10, b: 24 };

function Histogram({ data }) {
  const { t, fmtNumber } = useLang();
  const [hot, setHot] = useState(null);
  const bars = bucketMargins(data, 40);
  if (!bars.length) return null;
  const max = Math.max(...bars.map((b) => b.games));
  const bw = (W - PAD.l - PAD.r) / bars.length;
  const cur = hot != null ? bars[hot] : null;
  return (
    <div className="hi-chart">
      <p className="hi-readout" aria-live="polite">
        {cur ? <><b>{cur.tail ? t("hi.mg.tail", { n: cur.margin - 1 }) : t("hi.mg.pts", { n: cur.margin })}</b><span>{t("hi.mg.games", { n: fmtNumber(cur.games) })}</span></> : <span>{t("hi.mg.hover")}</span>}
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("hi.mg.chart_aria")} onPointerLeave={() => setHot(null)}>
        {bars.map((b, i) => {
          const h = (b.games / max) * (H - PAD.t - PAD.b);
          return <rect key={b.margin} x={PAD.l + i * bw + 0.5} y={H - PAD.b - h} width={Math.max(1, bw - 1)} height={h}
            className={`hi-bar${hot === i ? " on" : ""}`} onPointerEnter={() => setHot(i)} />;
        })}
        {bars.map((b, i) => (b.margin % 5 === 0 || b.tail) && <text key={`t${b.margin}`} x={PAD.l + i * bw + bw / 2} y={H - 6} className="hi-axis" textAnchor="middle">{b.tail ? `${b.margin - 1}+` : b.margin}</text>)}
      </svg>
    </div>
  );
}

function GameRows({ rows }) {
  const { t, fmtDate } = useLang();
  if (!rows?.length) return <p className="ex-muted">{t("hi.empty_list")}</p>;
  return (
    <ul className="hi-games">
      {rows.map((g) => (
        <li key={g.game_id}>
          <span className="dt">{fmtDate(g.game_date)}</span>
          <span className="mt"><b>{g.home}</b> {g.home_pts} – {g.away_pts} <b>{g.away}</b></span>
          <span className="mg">{t("hi.mg.by", { n: g.margin })}</span>
        </li>
      ))}
    </ul>
  );
}

export default function MarginsPage() {
  const { t, fmtNumber } = useLang();
  const [season, setSeason] = useState("");
  const [seasons, setSeasons] = useState([]);
  useEffect(() => { api.seasons().then((d) => setSeasons((d.seasons || []).map((s) => (typeof s === "string" ? s : s.season || s.id)).filter(Boolean))).catch(() => {}); }, []);
  const m = useHistory(() => history.margins({ limit: 15, season }), [season]);
  const d = m.data;
  return (
    <>
      <div className="hi-filters">
        <label><span>{t("hi.mg.season")}</span>
          <select value={season} onChange={(e) => setSeason(e.target.value)}>
            <option value="">{t("hi.mg.all")}</option>
            {seasons.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
      </div>
      <HistoryState loading={m.loading} error={m.error} noData={m.noData} onRetry={() => setSeason((s) => s)}>
        {d && (
          <>
            <div className="hi-stats">
              <div><b>{fmtNumber(d.games)}</b><span>{t("hi.mg.stat_games")}</span></div>
              <div><b>{d.mean_margin != null ? fmtNumber(d.mean_margin, { maximumFractionDigits: 1 }) : "—"}</b><span>{t("hi.mg.stat_mean")}</span></div>
            </div>
            <section className="hi-card"><div className="ex-h"><span>{t("hi.mg.dist")}</span></div><Histogram data={d.histogram} /></section>
            <div className="hi-grid2">
              <section className="hi-card"><div className="ex-h"><span>{t("hi.mg.biggest")}</span></div><GameRows rows={d.biggest} /></section>
              <section className="hi-card"><div className="ex-h"><span>{t("hi.mg.closest")}</span><em>{t("hi.mg.closest_hint")}</em></div><GameRows rows={d.closest} /></section>
            </div>
          </>
        )}
      </HistoryState>
    </>
  );
}
