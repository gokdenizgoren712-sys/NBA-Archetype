import { useMemo, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { history, lineScale, polyline } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";

const W = 640, H = 240;

function Timeline({ seasons }) {
  const { t, fmtNumber } = useLang();
  const [hover, setHover] = useState(null);
  const ends = seasons.map((s) => s.end_elo), peaks = seasons.map((s) => s.peak_elo);
  const sc = useMemo(() => lineScale([...ends, ...peaks], W, H), [seasons]); // eslint-disable-line react-hooks/exhaustive-deps
  const ticks = []; for (let v = sc.lo; v <= sc.hi; v += 50) ticks.push(v);
  const step = Math.max(1, Math.ceil(seasons.length / 7));
  const cur = hover != null ? seasons[hover] : seasons[seasons.length - 1];
  const onMove = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    let best = 0, bd = Infinity;
    seasons.forEach((_, i) => { const d = Math.abs(sc.x(i) - px); if (d < bd) { bd = d; best = i; } });
    setHover(best);
  };
  return (
    <div className="hi-chart">
      <p className="hi-readout" aria-live="polite">
        <b>{cur.season}</b>
        <span>{t("hi.elo.end")} {fmtNumber(cur.end_elo, { maximumFractionDigits: 0 })}</span>
        <span>{t("hi.elo.peak")} {fmtNumber(cur.peak_elo, { maximumFractionDigits: 0 })}</span>
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("hi.elo.chart_aria")} onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
        {ticks.map((v) => <g key={v}><line x1={sc.pad.l} x2={W - sc.pad.r} y1={sc.y(v)} y2={sc.y(v)} className="hi-grid" /><text x={sc.pad.l - 6} y={sc.y(v) + 4} className="hi-axis" textAnchor="end">{v}</text></g>)}
        {seasons.map((s, i) => i % step === 0 && <text key={s.season} x={sc.x(i)} y={H - 6} className="hi-axis" textAnchor="middle">{s.season.slice(0, 4)}</text>)}
        <path d={polyline(peaks, sc)} className="hi-line peak" />
        <path d={polyline(ends, sc)} className="hi-line end" />
        {hover != null && <line x1={sc.x(hover)} x2={sc.x(hover)} y1={sc.pad.t} y2={H - sc.pad.b} className="hi-cursor" />}
        {hover != null && <circle cx={sc.x(hover)} cy={sc.y(seasons[hover].end_elo)} r="4" className="hi-dot" />}
      </svg>
      <p className="hi-legend"><i className="end" />{t("hi.elo.end_long")} <i className="peak" />{t("hi.elo.peak_long")}</p>
    </div>
  );
}

export default function EloPage() {
  const { t, fmtNumber, fmtDate } = useLang();
  const [kind, setKind] = useState("peak");
  const [team, setTeam] = useState("");
  const cur = useHistory(() => history.eloCurrent(30), []);
  const top = useHistory(() => history.eloLeaderboard(kind, 25), [kind]);
  const sel = team || cur.data?.rows?.[0]?.franchise || "";
  const tl = useHistory(() => (sel ? history.eloTeam(sel) : Promise.resolve(null)), [sel]);
  const rows = cur.data?.rows || [];
  const lo = rows.length ? Math.min(...rows.map((r) => r.elo)) - 25 : 0, hi = rows.length ? Math.max(...rows.map((r) => r.elo)) : 1;

  return (
    <HistoryState loading={cur.loading} error={cur.error} noData={cur.noData} onRetry={() => window.location.reload()}>
      <div className="hi-grid2">
        <section className="hi-card">
          <div className="ex-h"><span>{t("hi.elo.current")}</span>{cur.data?.as_of && <em>{t("hi.as_of", { d: fmtDate(cur.data.as_of) })}</em>}</div>
          <ol className="hi-bars">
            {rows.map((r, i) => (
              <li key={r.franchise}>
                <button type="button" className={sel === r.franchise ? "on" : ""} onClick={() => setTeam(r.franchise)} aria-pressed={sel === r.franchise}>
                  <span className="rk">{i + 1}</span><span className="nm">{r.franchise}</span>
                  <span className="bar"><b style={{ width: `${Math.max(4, ((r.elo - lo) / (hi - lo || 1)) * 100)}%` }} /></span>
                  <span className="vl">{fmtNumber(r.elo, { maximumFractionDigits: 0 })}</span>
                </button>
              </li>
            ))}
          </ol>
        </section>

        <section className="hi-card">
          <div className="ex-h"><span>{t("hi.elo.timeline", { team: sel })}</span><em>{t("hi.elo.timeline_hint")}</em></div>
          <HistoryState loading={tl.loading} error={tl.error} noData={tl.noData}>
            {tl.data?.seasons?.length ? <Timeline key={sel} seasons={tl.data.seasons} /> : null}
          </HistoryState>
        </section>
      </div>

      <section className="hi-card">
        <div className="ex-h">
          <span>{t("hi.elo.alltime")}</span>
          <div className="ex-seg" role="tablist" aria-label={t("hi.elo.alltime")}>
            {[["peak", "hi.elo.peak"], ["end", "hi.elo.end"]].map(([k, l]) => <button key={k} role="tab" aria-selected={kind === k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{t(l)}</button>)}
          </div>
        </div>
        <HistoryState loading={top.loading} error={top.error} noData={top.noData}>
          <div className="hi-tablewrap">
            <table className="hi-table">
              <thead><tr><th>#</th><th>{t("hi.col.season")}</th><th>{t("hi.col.team")}</th><th className="num">{t("hi.elo.peak")}</th><th className="num">{t("hi.elo.end")}</th><th>{t("hi.col.peak_date")}</th></tr></thead>
              <tbody>
                {(top.data?.rows || []).map((r, i) => (
                  <tr key={`${r.season}-${r.franchise}`}>
                    <td>{i + 1}</td><td>{r.season}</td><td><b>{r.franchise}</b></td>
                    <td className="num">{fmtNumber(r.peak_elo, { maximumFractionDigits: 0 })}</td><td className="num">{fmtNumber(r.end_elo, { maximumFractionDigits: 0 })}</td>
                    <td>{r.peak_date ? fmtDate(r.peak_date) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </HistoryState>
      </section>
    </HistoryState>
  );
}
