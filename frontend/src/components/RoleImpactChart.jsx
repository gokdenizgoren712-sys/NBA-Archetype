/**
 * Season Role Impact Chart
 * Her rolün bu sezondaki kazanma korelasyonu + lig kapsama oranı.
 */
import { useState, useEffect } from "react";
import { api } from "../api";
import { useLang } from "../contexts/LanguageContext";

// "12" → EN "12%", TR "%12"
const fmtPctN = (n, lang) => (lang === "tr" ? `%${n}` : `${n}%`);

const ROLE_SHORT = {
  "Primary Creation":     "PRI",
  "Secondary Playmaking": "2ND",
  "Floor Spacing":        "SPC",
  "Interior Defense":     "INT",
  "Perimeter Defense":    "PER",
  "Physical Force":       "PHY",
  "Finishing":            "FIN",
  "Two-Way Defense":      "2WY",
  "Shot Creation":        "SCR",
  "Transition":           "TRN",
};

// Kazanma-korelasyonu şiddeti için dar, tematik bir sekans skalası — site
// genelindeki nötr/faint gri hiyerarşisiyle örtüşmüyor, GRADE_HEX/VAL_HEX gibi
// bu bileşene özgü küçük bir palet (bkz. DESIGN.md "one-off scale" prensibi).
const corrHex = (v) => {
  if (v >= 0.60) return "var(--blue-text)";
  if (v >= 0.40) return "#0ea5e9";
  if (v >= 0.25) return "#10b981";
  if (v >= 0.10) return "#4b5563";
  return "var(--text-faint)";
};

export default function RoleImpactChart() {
  const { t, lang } = useLang();
  const [data, setData]     = useState(null);
  const [sort, setSort]     = useState("impact"); // "impact" | "coverage" | "avg"
  const [open, setOpen]     = useState(false);

  useEffect(() => {
    fetch("/api/role-stats")
      .then(r => r.ok ? r.json() : Promise.reject(new Error(`${r.status}`)))
      .then(setData)
      .catch(console.error);
  }, []);

  if (!data?.roles) return null;

  const roles = [...data.roles].sort((a, b) => {
    if (sort === "impact")   return b.net_corr - a.net_corr;
    if (sort === "coverage") return b.coverage_rate - a.coverage_rate;
    return b.avg_score - a.avg_score;
  });

  const maxCorr = Math.max(...roles.map(r => r.net_corr));

  return (
    <div className="rounded-[var(--radius-frame)] overflow-hidden mb-6" style={{ background: "var(--bg-surface)", border: "1px solid var(--border)" }}>
      {/* Header — tıklanınca genişler */}
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full p-4 flex items-center justify-between transition-colors"
        style={{ "--hover-bg": "var(--bg-elevated)" }}
        onMouseEnter={e => e.currentTarget.style.background = "var(--bg-elevated)"}
        onMouseLeave={e => e.currentTarget.style.background = "transparent"}
      >
        <div className="flex items-center gap-3">
          <span className="font-semibold text-sm" style={{ color: "var(--text-primary)" }}>{t("lu.ri.title")}</span>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>{t("lu.ri.sub", { season: data.season, n: data.n_qualified })}</span>
          {/* Mini preview — top 3 rolls */}
          {!open && (
            <div className="flex gap-1.5 ml-2">
              {data.by_impact.slice(0, 3).map((slot, i) => {
                const hex = i === 0 ? "var(--blue-text)" : i === 1 ? "#0ea5e9" : "#10b981";
                return (
                  <span key={slot} className="text-xs px-1.5 py-0.5 rounded font-mono"
                    style={{ background: `color-mix(in srgb, ${hex} 15%, transparent)`, color: hex }}>
                    {ROLE_SHORT[slot] || slot}
                  </span>
                );
              })}
              <span className="text-xs self-center" style={{ color: "var(--text-faint)" }}>{t("lu.ri.wins")}</span>
            </div>
          )}
        </div>
        <span className="text-sm" style={{ color: "var(--text-muted)" }}>{open ? "−" : "+"}</span>
      </button>

      {open && (
        <div className="px-4 pb-4">
          {/* Insight text */}
          <div className="text-xs rounded-[var(--radius-frame)] p-3 mb-4 leading-relaxed" style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}>
            <span className="font-medium" style={{ color: "var(--blue-text)" }}>{t("lu.ri.formula")}</span>
            {t(`lu.slot.${data.by_impact[0]}`)} (r={roles.find(r=>r.slot===data.by_impact[0])?.net_corr.toFixed(2)}) {t("lu.ri.and")}{" "}
            {t(`lu.slot.${data.by_impact[1]}`)} (r={roles.find(r=>r.slot===data.by_impact[1])?.net_corr.toFixed(2)})
            {" "}{t("lu.ri.are")}{" "}
            <span style={{ color: "var(--text-primary)" }}>{t("lu.ri.spacing_pre")}</span>{t("lu.ri.spacing_mid")}{" "}
            <span className="text-yamabuki">
              {fmtPctN((data.roles.find(r=>r.slot==="Floor Spacing")?.coverage_rate * 100).toFixed(0), lang)}
            </span> {t("lu.ri.spacing_post")}
          </div>

          {/* Sort buttons */}
          <div className="flex gap-1 mb-3">
            {["impact","coverage","avg"].map((k)=>(
              <button key={k} onClick={() => setSort(k)}
                className={`text-xs px-2 py-1 rounded transition-colors ${
                  sort === k
                    ? "bg-[var(--accent)] text-[var(--bg-base)]"
                    : "bg-[var(--bg-elevated)] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}>{t(`lu.ri.sort.${k}`)}</button>
            ))}
          </div>

          {/* Chart */}
          <div className="space-y-2">
            {roles.map(r => {
              const barW = sort === "impact"
                ? (r.net_corr / maxCorr) * 100
                : sort === "coverage"
                ? r.coverage_rate * 100
                : r.avg_score * 100;

              const secondary = sort === "impact"
                ? t("lu.ri.cov", { pct: (r.coverage_rate * 100).toFixed(0), n: r.n_players })
                : sort === "coverage"
                ? t("lu.ri.corr", { v: `${r.net_corr > 0 ? "+" : ""}${r.net_corr.toFixed(2)}` })
                : t("lu.ri.corr", { v: `${r.net_corr > 0 ? "+" : ""}${r.net_corr.toFixed(2)}` });

              return (
                <div key={r.slot} className="flex items-center gap-2">
                  <span className="w-6 text-xs font-mono shrink-0" style={{ color: "var(--text-faint)" }}>
                    {ROLE_SHORT[r.slot]}
                  </span>
                  <span className="w-32 text-xs shrink-0 truncate" style={{ color: "var(--text-muted)" }}>{t(`lu.slot.${r.slot}`)}</span>
                  <div className="flex-1 h-3 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                    <div
                      className="h-full rounded-full transition-all"
                      style={{ width: `${Math.max(barW, 2)}%`, background: corrHex(r.net_corr) }}
                    />
                  </div>
                  <span className="w-10 text-right text-xs font-mono shrink-0" style={{ color: corrHex(r.net_corr) }}>
                    {sort === "impact"
                      ? `+${r.net_corr.toFixed(2)}`
                      : sort === "coverage"
                      ? fmtPctN((r.coverage_rate*100).toFixed(0), lang)
                      : (r.avg_score*100).toFixed(0)}
                  </span>
                  <span className="w-28 text-xs shrink-0" style={{ color: "var(--text-faint)" }}>{secondary}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
