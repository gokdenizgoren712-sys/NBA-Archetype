import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { COURT_PATHS, COURT_VIEW, diffColor, hexPoints, hexScale, history } from "../../lib/history";
import { useDebounced, useHistory, useSeasons } from "../history/useHistory";
import { HistoryState } from "../history/HistoryHub";
import { SeasonSelect } from "../history/parts";
import { PlayerSearch, SearchHint } from "./labParts";

// Altıgen şut haritası: boyut = atış sıklığı, renk = lig ortalamasına göre isabet farkı. Koordinat 1/10 ft, pota (0,0).
function Court({ d }) {
  const { t, fmtNumber, fmtPct } = useLang();
  const [hot, setHot] = useState(null);
  const max = Math.max(1, ...d.hexes.map((h) => h.fga));
  const cur = hot != null ? d.hexes[hot] : null;
  const v = COURT_VIEW;
  return (
    <div className="hi-chart lab-court">
      <p className="hi-readout" aria-live="polite">
        {cur ? (
          <><b>{fmtNumber(cur.fgm)}/{fmtNumber(cur.fga)} ({fmtPct(cur.fg_pct)})</b>
            <span>{cur.league_pct != null ? t("lab.sh.league", { pct: fmtPct(cur.league_pct) }) : t("lab.sh.no_league")}</span></>
        ) : <span>{t("lab.sh.hover")}</span>}
      </p>
      <svg viewBox={`${v.x} ${v.y} ${v.w} ${v.h}`} role="img" aria-label={t("lab.sh.aria", { player: d.player })} onPointerLeave={() => setHot(null)}>
        <g transform="scale(1 -1)">
          <g fill="none" stroke="rgba(255,255,255,.28)" strokeWidth="2">{COURT_PATHS.map((p) => <path key={p} d={p} />)}<circle r="7.5" /></g>
          {d.hexes.map((h, i) => (
            <polygon key={`${h.hx}-${h.hy}`} points={hexPoints(h.hx, h.hy, d.hex_size * hexScale(h.fga, max))} fill={diffColor(h.diff)}
              stroke={hot === i ? "#fff" : "none"} strokeWidth="2" onPointerEnter={() => setHot(i)} onClick={() => setHot(i)} />
          ))}
        </g>
      </svg>
      <p className="hi-legend"><i className="neg" />{t("lab.sh.below")}<i className="pos" />{t("lab.sh.above")}<span>{t("lab.sh.size")}</span></p>
    </div>
  );
}

export default function ShotMapPage() {
  const { t, fmtNumber, fmtPct } = useLang();
  const seasons = useSeasons("f4");
  const [season, setSeason] = useState(""), [q, setQ] = useState(""), [pid, setPid] = useState(null);
  const pq = useDebounced(q, 2);
  const r = useHistory(() => (pq || pid ? history.shotMap({ season, player: pid ? undefined : pq, person_id: pid || undefined }) : Promise.resolve(null)), [season, pq, pid]);
  const d = r.data;
  return (
    <>
      <div className="hi-filters">
        <SeasonSelect value={season} onChange={setSeason} seasons={seasons} />
        <PlayerSearch value={q} onChange={(v) => { setQ(v); setPid(null); }} />
      </div>
      {!pq && !pid && <SearchHint idle />}
      {(pq || pid) && (
        <HistoryState loading={r.loading} error={r.error?.notFound ? null : r.error} noData={r.noData}>
          {r.error?.notFound && <SearchHint error={r.error} />}
          {d && (
            <section className="hi-card">
              <div className="ex-h"><span>{d.player}</span><em>{d.season}</em></div>
              <div className="hi-stats">
                <div><b>{fmtNumber(d.total_fga)}</b><span>{t("lab.sm.fga")}</span></div>
                <div><b>{fmtNumber(d.total_fgm)}</b><span>{t("lab.sh.fgm")}</span></div>
                <div><b>{d.total_fga ? fmtPct(d.total_fgm / d.total_fga) : "—"}</b><span>{t("lab.sm.fg")}</span></div>
              </div>
              {d.hexes?.length ? <Court d={d} /> : <p className="ex-muted">{t("lab.empty")}</p>}
            </section>
          )}
        </HistoryState>
      )}
    </>
  );
}
