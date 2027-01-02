// Tasarım 10 — 2026-27 fikstür planlayıcı: takım × fantezi haftası ısı haritası.
import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { BAD, ErrorNote, GOOD, HeatCell, SkeletonList } from "./ui";
import { useAsync, useIsPhone } from "./useFantasy";

const MODES = ["g", "b2b", "light"];
const RANGES = [[0, 6], [6, 12], [12, 18], [18, 24]];

function PoList({ title, list, color, max }) {
  return (
    <div className="fz-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 10 }}>
      <span className="fz-sub" style={{ fontSize: 13 }}>{title}</span>
      {list.map((r) => (
        <div key={r.t} style={{ display: "grid", gridTemplateColumns: "40px minmax(0,1fr) 24px", gap: 10, alignItems: "center" }}>
          <span className="fz-num" style={{ fontSize: 15 }}>{r.t}</span>
          <div style={{ height: 6, borderRadius: 4, background: "var(--field)" }}><div style={{ height: "100%", width: `${(r.po / max) * 100}%`, borderRadius: 4, background: color }} /></div>
          <span className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{r.po}</span>
        </div>
      ))}
    </div>
  );
}

export default function FantasySchedule() {
  const { t, fmtDate } = useLang();
  const fmtDay = (iso) => fmtDate(new Date(`${iso}T00:00:00`), { month: "short", day: "numeric" });
  const phone = useIsPhone();
  const [mode, setMode] = useState("g");
  const [range, setRange] = useState(3);
  const [allTeams, setAllTeams] = useState(false);
  const { data, error, loading, reload } = useAsync(() => fz.schedule(), "schedule");

  if (error && !data) return <div className="fz-page"><ErrorNote error={error} onRetry={reload} what={t("fz.sch.what")} /></div>;
  if (loading && !data) return <div className="fz-page"><SkeletonList rows={10} height={30} /></div>;

  const weeks = data.weeks;
  const playoffWeeks = weeks.filter((w) => w.is_playoff);
  const poSet = new Set(playoffWeeks.map((w) => w.week));
  const rows = Object.entries(data.teams).map(([tm, ws]) => ({
    t: tm, ws, po: ws.filter((w) => poSet.has(w.week)).reduce((a, w) => a + w.games, 0),
  })).sort((a, b) => a.t.localeCompare(b.t));
  const byPo = [...rows].sort((a, b) => b.po - a.po || a.t.localeCompare(b.t));
  const maxPo = byPo[0]?.po || 1;
  const poAvg = rows.reduce((a, r) => a + r.po, 0) / (rows.length || 1);
  const cupWeeks = new Set(rows[0]?.ws.filter((w) => w.pending_expected > 0.01).map((w) => w.week));
  const asWeek = weeks.find((w) => w.all_star_merged);
  const tag = (w) => (w.is_playoff ? "PO" : w.all_star_merged ? "ASB" : cupWeeks.has(w.week) ? "Cup" : "");
  const first = playoffWeeks[0], last = playoffWeeks[playoffWeeks.length - 1];


  const [a0, a1] = RANGES[range];
  const phoneRows = (range === 3 ? byPo : rows).slice(0, allTeams ? 30 : 14);

  return (
    <>
      <SEO title={t("fz.sch.seo_title")} description={t("fz.sch.seo_desc")} path="/basketball/fantasy/schedule" />
      <div className="fz-page" style={{ gap: 22, maxWidth: 1400 }}>
        <div className="fz-head">
          <div className="fz-head-l">
            <p className="pa-eyebrow">{t("fz.sch.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.sch.h1")}</h1>
            <span className="fz-sub">
              {t("fz.sch.weeks", { n: weeks.length })}{asWeek ? t("fz.sch.allstar", { n: asWeek.week }) : ""}
              {first ? t("fz.sch.po_weeks", { a: first.week, b: last.week, d1: fmtDay(first.start), d2: fmtDay(last.end) }) : ""}
            </span>
          </div>
          <div className={`fz-seg${phone ? " scroll" : ""}`}>
            {MODES.map((k) => <button key={k} className={mode === k ? "on" : ""} onClick={() => setMode(k)}>{t(`fz.sch.mode.${k}`)}</button>)}
          </div>
        </div>

        {!phone ? (
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr) minmax(0,1.2fr)", gap: 14 }}>
            <PoList title={t("fz.sch.most")} list={byPo.slice(0, 5)} color={GOOD} max={maxPo} />
            <PoList title={t("fz.sch.fewest")} list={byPo.slice(-5).reverse()} color={BAD} max={maxPo} />
            <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: "6px 4px" }}>
              <span className="fz-h2">{t("fz.sch.po_sum")}</span>
              <span className="fz-sub" style={{ lineHeight: 1.55 }}>
                {rich(t("fz.sch.po_sum_d", { an: byPo[byPo.length - 1].po, w1: first?.week, w2: last?.week, bn: byPo[0].po, avg: poAvg.toFixed(1) }), {
                  a: <span style={{ color: "var(--text-primary)" }}>{byPo[byPo.length - 1].t}</span>, b: <span style={{ color: "var(--text-primary)" }}>{byPo[0].t}</span>,
                })}
              </span>
              {cupWeeks.size > 0 && (
                <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.5 }}>
                  {t(cupWeeks.size > 1 ? "fz.sch.cup_many" : "fz.sch.cup_one", { list: [...cupWeeks].join(t("fz.sch.and")) })}
                </span>
              )}
            </div>
          </div>
        ) : (
          <div className="fz-card" style={{ padding: "14px 16px", fontSize: 14, lineHeight: 1.5, color: "var(--text-muted)" }}>
            {rich(t("fz.sch.phone_po", { a: first?.week, b: last?.week, avg: poAvg.toFixed(1) }), {
              x: <span style={{ color: "var(--text-primary)" }}>{byPo[0].t} {byPo[0].po}</span>, y: <span style={{ color: "var(--text-primary)" }}>{byPo[byPo.length - 1].t} {byPo[byPo.length - 1].po}</span>,
            })}
          </div>
        )}

        {!phone ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 3, overflowX: "auto" }}>
            <div style={{ display: "grid", gridTemplateColumns: `48px repeat(${weeks.length}, minmax(28px,1fr))`, gap: 3, height: 18 }}>
              <span />{weeks.map((w) => <span key={w.week} className="fz-meta" style={{ textAlign: "center", color: w.is_playoff ? "var(--text-primary)" : "var(--text-muted)" }}>{tag(w)}</span>)}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: `48px repeat(${weeks.length}, minmax(28px,1fr))`, gap: 3, paddingBottom: 4 }}>
              <span />{weeks.map((w) => (
                <span key={w.week} title={`${fmtDay(w.start)} – ${fmtDay(w.end)}`}
                  style={{ fontSize: 12, fontWeight: 600, textAlign: "center", color: w.is_playoff ? "var(--text-primary)" : "var(--text-muted)" }}>{w.week}</span>
              ))}
            </div>
            {rows.map((r) => (
              <div key={r.t} style={{ display: "grid", gridTemplateColumns: `48px repeat(${weeks.length}, minmax(28px,1fr))`, gap: 3 }}>
                <span className="fz-num" style={{ fontSize: 14, display: "flex", alignItems: "center" }}>{r.t}</span>
                {r.ws.map((w) => <HeatCell key={w.week} w={w} mode={mode} />)}
              </div>
            ))}
          </div>
        ) : (
          <>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 4 }}>
              {RANGES.map(([ra, rb], i) => (
                <button key={ra} className={`fz-btn${i === range ? " light" : ""}`} style={{ height: 44 }} onClick={() => setRange(i)}>{t("fz.sch.range", { a: ra + 1, b: rb })}</button>
              ))}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
              <div style={{ display: "grid", gridTemplateColumns: "48px repeat(6, minmax(0,1fr)) 36px", gap: 3, paddingBottom: 4 }}>
                <span />{weeks.slice(a0, a1).map((w) => <span key={w.week} style={{ fontSize: 12, fontWeight: 600, textAlign: "center", color: w.is_playoff ? "var(--text-primary)" : "var(--text-muted)" }}>{w.week}</span>)}
                <span className="fz-meta" style={{ textAlign: "right" }}>PO</span>
              </div>
              {phoneRows.map((r) => (
                <div key={r.t} style={{ display: "grid", gridTemplateColumns: "48px repeat(6, minmax(0,1fr)) 36px", gap: 3 }}>
                  <span className="fz-num" style={{ fontSize: 14, display: "flex", alignItems: "center" }}>{r.t}</span>
                  {r.ws.slice(a0, a1).map((w) => <HeatCell key={w.week} w={w} mode={mode} height={36} />)}
                  <span className="fz-num" style={{ fontSize: 15, display: "flex", alignItems: "center", justifyContent: "flex-end" }}>{r.po}</span>
                </div>
              ))}
              {!allTeams && <button className="fz-btn" style={{ marginTop: 10 }} onClick={() => setAllTeams(true)}>{t("fz.sch.show_all")}</button>}
            </div>
          </>
        )}
        <span className="fz-meta">{t("fz.sch.legend")}</span>
      </div>
    </>
  );
}
