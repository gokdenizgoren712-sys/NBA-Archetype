import { useMemo, useRef, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { cellAt, gridBounds, heat, history, mergePairs } from "../../lib/history";
import { useHistory } from "./useHistory";
import { HistoryState } from "./HistoryHub";

const CELL = 6;   // viewBox birimi / hücre

function Grid({ pairs, mark, onPick }) {
  const { t, tp, fmtNumber, fmtDate } = useLang();
  const ref = useRef(null);
  const [hot, setHot] = useState(null);
  const b = useMemo(() => gridBounds(pairs), [pairs]);
  const byKey = useMemo(() => new Map(pairs.map((p) => [`${p.winner}-${p.loser}`, p])), [pairs]);
  const max = useMemo(() => pairs.reduce((m, p) => Math.max(m, p.count), 1), [pairs]);
  if (!b) return null;
  const W = b.cols * CELL, H = b.rows * CELL;
  const locate = (e) => {
    const r = ref.current.getBoundingClientRect();
    return cellAt(b, ((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H, W, H);
  };
  const info = hot && (byKey.get(`${hot.winner}-${hot.loser}`) || { ...hot, count: 0 });
  const xTicks = [], yTicks = [];
  for (let v = Math.ceil(b.minL / 10) * 10; v <= b.maxL; v += 10) xTicks.push(v);
  for (let v = Math.ceil(b.minW / 10) * 10; v <= b.maxW; v += 10) yTicks.push(v);
  const px = (l) => (l - b.minL) * CELL, py = (w) => (b.maxW - w) * CELL;
  return (
    <div className="hi-scori">
      <p className="hi-readout" aria-live="polite">
        {info
          ? <><b>{info.winner}–{info.loser}</b>{info.count > 0
            ? <span>{tp("hi.sc.seen", info.count)}{info.first_date ? ` · ${t("hi.sc.first", { d: fmtDate(info.first_date) })}` : ""}</span>
            : <span className="new">{t("hi.sc.never")}</span>}</>
          : <span>{t("hi.sc.hover")}</span>}
      </p>
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="hi-scgrid" role="img" aria-label={t("hi.sc.grid_aria")}
        preserveAspectRatio="xMidYMid meet" style={{ aspectRatio: `${W} / ${H}` }}
        onPointerMove={(e) => setHot(locate(e))} onPointerLeave={() => setHot(null)} onClick={(e) => { const c = locate(e); if (c) onPick(c); }}>
        {yTicks.map((v) => <line key={`y${v}`} x1="0" x2={W} y1={py(v) + CELL / 2} y2={py(v) + CELL / 2} className="hi-grid" />)}
        {xTicks.map((v) => <line key={`x${v}`} y1="0" y2={H} x1={px(v) + CELL / 2} x2={px(v) + CELL / 2} className="hi-grid" />)}
        {pairs.map((p) => (
          <rect key={`${p.winner}-${p.loser}`} x={px(p.loser)} y={py(p.winner)} width={CELL - 0.6} height={CELL - 0.6}
            className={p.count === 1 ? "hi-cell one" : "hi-cell"} style={p.count === 1 ? undefined : { opacity: heat(p.count, max) }} />
        ))}
        {mark && <rect x={px(mark.loser) - 1} y={py(mark.winner) - 1} width={CELL + 1.4} height={CELL + 1.4} className="hi-mark" />}
        {hot && <rect x={px(hot.loser)} y={py(hot.winner)} width={CELL} height={CELL} className="hi-hot" />}
      </svg>
      <div className="hi-axes">
        <span>{t("hi.sc.axis_x", { a: b.minL, b: b.maxL })}</span>
        <span>{t("hi.sc.axis_y", { a: b.minW, b: b.maxW })}</span>
      </div>
      <p className="hi-legend"><i className="one" />{t("hi.sc.legend_one")} <i className="many" />{t("hi.sc.legend_many")} <i className="none" />{t("hi.sc.legend_none")}</p>
    </div>
  );
}

function Lookup({ onResult }) {
  const { t, tp, fmtDate } = useLang();
  const [w, setW] = useState(""), [l, setL] = useState("");
  const [res, setRes] = useState(null), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const ok = Number(w) > Number(l) && Number(l) >= 0 && w !== "" && l !== "";
  const submit = async (e) => {
    e.preventDefault(); if (!ok) return;
    setBusy(true); setErr("");
    try { const r = await history.scorigamiLookup(Number(w), Number(l)); setRes(r); onResult({ winner: r.winner, loser: r.loser }); }
    catch (x) { setRes(null); setErr(x.message); }
    setBusy(false);
  };
  return (
    <form className="hi-lookup" onSubmit={submit}>
      <div className="ex-h"><span>{t("hi.sc.lookup")}</span></div>
      <div className="hi-lookup-row">
        <label><span>{t("hi.sc.winner")}</span><input inputMode="numeric" pattern="[0-9]*" value={w} onChange={(e) => setW(e.target.value.replace(/\D/g, "").slice(0, 3))} placeholder="112" /></label>
        <b aria-hidden="true">–</b>
        <label><span>{t("hi.sc.loser")}</span><input inputMode="numeric" pattern="[0-9]*" value={l} onChange={(e) => setL(e.target.value.replace(/\D/g, "").slice(0, 3))} placeholder="104" /></label>
        <button type="submit" className="pa-btn primary" disabled={!ok || busy}>{t("hi.sc.check")}</button>
      </div>
      {w !== "" && l !== "" && !ok && <p className="hi-note">{t("hi.sc.order")}</p>}
      {err && <p className="hi-note bad" role="alert">{err}</p>}
      {res && (
        <p className={`hi-result${res.scorigami ? " new" : ""}`} role="status">
          {res.scorigami ? t("hi.sc.res_new", { w: res.winner, l: res.loser })
            : tp("hi.sc.res_seen", res.count, { w: res.winner, l: res.loser, d: res.first_date ? fmtDate(res.first_date) : "—" })}
        </p>
      )}
    </form>
  );
}

export default function ScorigamiPage() {
  const { t, fmtNumber } = useLang();
  const [mark, setMark] = useState(null);
  const all = useHistory(() => history.scorigami({ limit: 5000 }), []);
  const uniq = useHistory(() => history.scorigami({ unique_only: true, limit: 5000 }), []);
  const pairs = useMemo(() => mergePairs(all.data?.pairs, uniq.data?.pairs), [all.data, uniq.data]);
  const d = all.data;
  return (
    <HistoryState loading={all.loading} error={all.error} noData={all.noData} onRetry={() => window.location.reload()}>
      {d && (
        <div className="hi-stats">
          <div><b>{fmtNumber(d.games)}</b><span>{t("hi.sc.games")}</span></div>
          <div><b>{fmtNumber(d.distinct)}</b><span>{t("hi.sc.distinct")}</span></div>
          <div><b>{fmtNumber(d.unique)}</b><span>{t("hi.sc.unique")}</span></div>
        </div>
      )}
      <div className="hi-grid2 sc">
        <section className="hi-card"><Grid pairs={pairs} mark={mark} onPick={setMark} /></section>
        <section className="hi-card"><Lookup onResult={setMark} /></section>
      </div>
    </HistoryState>
  );
}
