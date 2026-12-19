import { useLayoutEffect, useState } from "react";
import { labelPlacements } from "./duelModel";

const ARCH_COLOR = { Engine: "#fb923c", Ecosystem: "#4ade80", Hub: "#2dd4bf", Connector: "#c084fc", Creator: "#fb7185", Anchor: "#60a5fa", Spacer: "#22d3ee", Finisher: "#a3e635", Force: "#f87171", Initiator: "#FFB11B", Stopper: "#d1d5db", "Rim Runner": "#34d399" };

/** Beşli içi en uyumlu ≤3 ikili (sunucu pair_fit): kartlar arasında yay + "Fit NN" etiketi. Konum DOM'dan ölçülür. */
export default function BondLayer({ rowRef, pairs, lineupIds, byId, t }) {
  const [boxes, setBoxes] = useState({ w: 0, h: 0, pos: {} });
  const key = lineupIds.join("|");
  useLayoutEffect(() => {
    const row = rowRef.current;
    if (!row) return undefined;
    const measure = () => {
      const r = row.getBoundingClientRect(); const pos = {};
      row.querySelectorAll("[data-card]").forEach((el) => { const b = el.getBoundingClientRect(); pos[el.dataset.card] = { x: b.left - r.left + b.width / 2, y: b.top - r.top, h: b.height }; });
      setBoxes({ w: r.width, h: r.height, pos });
    };
    measure();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    ro?.observe(row); window.addEventListener("resize", measure);
    return () => { ro?.disconnect(); window.removeEventListener("resize", measure); };
  }, [key, rowRef]);
  const drawn = labelPlacements(pairs.slice(0, 3), boxes.pos);
  if (!drawn.length || !boxes.w) return null;
  return (
    <svg className="duel-bonds" width={boxes.w} height={boxes.h} style={{ top: 0 }} aria-hidden="true">
      {drawn.map((d, i) => {
        const { pair: p, a, b } = d;
        const ca = ARCH_COLOR[byId[p.a]?.primary_arch] || "#999"; const cb = ARCH_COLOR[byId[p.b]?.primary_arch] || "#999";
        return (
          <g key={`${p.a}-${p.b}`}>
            <defs><linearGradient id={`bond-${i}`} gradientUnits="userSpaceOnUse" x1={a.x} x2={b.x} y1="0" y2="0"><stop offset="0" stopColor={ca} /><stop offset="1" stopColor={cb} /></linearGradient></defs>
            <path d={`M${a.x} ${d.y0} Q${d.cx} ${d.cy} ${b.x} ${d.y0}`} fill="none" stroke={`url(#bond-${i})`} strokeWidth="3" strokeLinecap="round" opacity=".95" />
            <g transform={`translate(${d.x} ${d.y - 3})`}>
              <rect x="-26" y="-9" width="52" height="16" rx="8" fill="rgba(0,0,0,.78)" /><text x="0" y="3" textAnchor="middle" fontSize="10" fontWeight="700" fill="#fff" fontFamily="inherit">{t("duel_pair_fit")} {Math.round(p.affinity * 100)}</text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}
