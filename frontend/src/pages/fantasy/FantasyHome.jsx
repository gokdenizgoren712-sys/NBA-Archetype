// Tasarım 1 — Fantezi ana sayfası: ligi kur, planı al; kayıtlı ligler ve draftlar.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import PaIcon from "../../components/shell/PaIcon";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich.jsx";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { FORMATS, useFantasy } from "./useFantasy";
import YahooCard from "./YahooCard";

function daysUntil(iso) {
  if (!iso) return null;
  const d = Math.ceil((new Date(`${iso}T00:00:00`) - new Date()) / 864e5);
  return d;
}

const KINDS = ["league", "mock", "assistant"];

export default function FantasyHome() {
  const f = useFantasy();
  const navigate = useNavigate();
  const { t, tp, fmtDate } = useLang();
  const { isLoggedIn } = useAuth();
  const openingLabel = (iso) => (iso ? fmtDate(new Date(`${iso}T00:00:00`), { weekday: "short", month: "short", day: "numeric" }) : "");
  const [saved, setSaved] = useState(null);

  useEffect(() => {
    if (!isLoggedIn) { setSaved(null); return; }
    fz.drafts.list().then((d) => setSaved(d.drafts || [])).catch(() => setSaved([]));
  }, [isLoggedIn]);

  const days = daysUntil(f.meta?.opening_night);
  const go = (path) => navigate(`/basketball/fantasy${path}`);
  // Sezon başladıysa draft asistanının yerini ADP kıyası alır (ızgara 5 sütun).
  const inSeason = !!f.meta?.inseason_as_of;
  const shortcuts = [
    ...(inSeason ? [{ k: "adp", t: t("fz.home.sc.adp.t"), d: t("fz.home.sc.adp.d"), m: t("fz.home.sc.adp.m"), to: "/adp" }] : []),
    { k: "rank", t: t("fz.home.sc.rank.t"), d: t("fz.home.sc.rank.d"), m: f.meta ? t("fz.home.sc.rank.m", { n: f.meta.players }) : "", to: "/rankings" },
    { k: "plan", t: t("fz.home.sc.plan.t"), d: t("fz.home.sc.plan.d"), m: t("fz.home.sc.plan.m", { s: f.s, t: f.t }), to: "/draft-plan" },
    { k: "mock", t: t("fz.home.sc.mock.t"), d: t("fz.home.sc.mock.d", { n: f.t - 1 }), m: t("fz.home.sc.mock.m", { n: f.rosterSize }), to: "/mock" },
    ...(inSeason ? [] : [{ k: "asst", t: t("fz.home.sc.asst.t"), d: t("fz.home.sc.asst.d"), m: t("fz.home.sc.asst.m"), to: "/assistant" }]),
    { k: "sched", t: t("fz.home.sc.sched.t"), d: t("fz.home.sc.sched.d"), m: f.meta ? t("fz.home.sc.sched.m", { n: f.meta.weeks }) : "", to: "/schedule" },
  ];

  return (
    <>
      <SEO title={t("fz.home.seo_title")} description={t("fz.home.seo_desc")} path="/basketball/fantasy" />
      <div className="fz-page">
        <div className="fz-two">
          <div style={{ display: "flex", flexDirection: "column", gap: 28, minWidth: 0 }}>
            <div className="fz-head">
              <div className="fz-head-l">
                <p className="pa-eyebrow">{t("fz.home.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.home.h1")}</h1>
                <span className="fz-sub" style={{ fontSize: 15 }}>
                  <span className="fz-desk-only">{t("fz.home.sub")}</span>
                  <span className="fz-phone-only">
                    {days != null && days > 0 ? rich(t("fz.home.opening_in", { date: openingLabel(f.meta?.opening_night) }), { days: <b style={{ color: "var(--text-primary)", fontWeight: 600 }}>{tp("fz.home.days", days)}</b> }) : t("fz.home.season_on")}
                  </span>
                </span>
              </div>
              {days != null && days > 0 && (
                <div className="fz-desk-only" style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
                  <span className="fz-meta">{t("fz.home.opening", { date: openingLabel(f.meta?.opening_night) })}</span>
                  <span className="fz-num" style={{ fontSize: 40, lineHeight: 1 }}>{days} <span style={{ fontSize: 18, color: "var(--text-muted)" }}>{tp("fz.home.days_word", days)}</span></span>
                </div>
              )}
            </div>

            <YahooCard />

            <div className="fz-card" style={{ padding: 24, display: "flex", flexDirection: "column", gap: 22 }}>
              <span className="fz-h2">{t("fz.home.setup")}</span>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.bar.format")}</span>
                <div className="fz-seg dark lg" style={{ flexWrap: "wrap" }}>
                  {FORMATS.map((o) => (
                    <button key={o.k} className={!f.isCustom && f.f === o.k ? "on" : ""} onClick={() => f.set({ f: o.k })}>{t(`fz.fmt.${o.k}.label`)}</button>
                  ))}
                  <button className={f.isCustom ? "on" : ""} onClick={f.openSettings}>{f.isCustom ? f.fmtInfo.label : t("fz.fmt.custom_dots")}</button>
                </div>
                <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{f.fmtInfo.d}</span>
              </div>
              <div style={{ display: "flex", gap: 40, flexWrap: "wrap" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.slots.teams")}</span>
                  <div className="fz-stepper">
                    <button aria-label={t("fz.slots.fewer")} disabled={f.t <= 6} onClick={() => f.set({ t: f.t - 1 })}>−</button>
                    <span className="v">{f.t}</span>
                    <button aria-label={t("fz.slots.more")} disabled={f.t >= 16} onClick={() => f.set({ t: f.t + 1 })}>+</button>
                  </div>
                  <span className="fz-meta">6–16</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 10, flex: "1 1 284px", minWidth: 0 }}>
                  <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.slots.slot")}</span>
                  <div className="fz-slots">
                    {Array.from({ length: f.t }, (_, i) => i + 1).map((n) => (
                      <button key={n} className={n === f.s ? "on" : ""} aria-pressed={n === f.s} onClick={() => f.set({ s: n })}>{n}</button>
                    ))}
                  </div>
                  <span className="fz-meta">{rich(t("fz.slots.snake"), { picks: <span style={{ color: "var(--text-primary)" }}>{f.picks.slice(0, 5).join(", ")}</span> })}</span>
                </div>
              </div>
              <div className="fz-desk-only" style={{ display: "flex", gap: 10 }}>
                <button className="fz-gold" onClick={() => go("/draft-plan")}>{t("fz.home.plan_btn")}</button>
                <button className="fz-btn lg" onClick={() => go("/mock")}>{t("fz.home.mock_btn")}</button>
              </div>
            </div>

            <div className="fz-desk-only fz-steps">
              {shortcuts.map((s, i) => (
                <button key={s.k} onClick={() => go(s.to)} className="fz-step">
                  <b className="n">{String(i + 1).padStart(2, "0")}</b>
                  <span className="fz-h3">{s.t}</span>
                  <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45, flex: 1 }}>{s.d}</span>
                  <span className="fz-meta">{s.m}</span>
                </button>
              ))}
            </div>
            <div className="fz-phone-only" style={{ display: "flex", flexDirection: "column" }}>
              {shortcuts.map((s) => (
                <button key={s.k} onClick={() => go(s.to)} className="fz-row"
                  style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, minHeight: 60,
                           border: 0, background: "none", color: "inherit", textAlign: "left", padding: 0 }}>
                  <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                    <span className="fz-d" style={{ fontSize: 17 }}>{s.t}</span>
                    <span className="fz-sub" style={{ fontSize: 13 }}>{s.d}</span>
                  </span>
                  <span style={{ transform: "rotate(-90deg)", display: "flex" }}><PaIcon name="chevron" size={16} style={{ color: "var(--text-muted)" }} /></span>
                </button>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
            {!isLoggedIn ? (
              <div className="fz-card" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
                <span style={{ fontSize: 15, fontWeight: 600 }}>{t("fz.home.save_title")}</span>
                <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{t("fz.home.save_body")}</span>
                <button className="fz-btn" onClick={() => navigate("/login")}>{t("fz.sign_in")}</button>
              </div>
            ) : KINDS.map((kind) => {
              const rows = (saved || []).filter((d) => d.kind === kind).slice(0, 3);
              return (
                <div key={kind} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingBottom: 6 }}>
                    <span className="fz-h3">{t(`fz.home.grp.${kind}`)}</span>
                    <button className="fz-link" onClick={() => go(`/saved?tab=${kind}`)}>{t("fz.home.view_all")}</button>
                  </div>
                  {saved == null && <span className="fz-skel" style={{ height: 40 }} />}
                  {rows.map((r) => (
                    <button key={r.id} className="fz-row" onClick={() => go(`/saved?open=${r.id}`)}
                      style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, minHeight: 56,
                               border: 0, background: "none", color: "inherit", textAlign: "left", padding: 0, cursor: "pointer" }}>
                      <span style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0 }}>
                        <span style={{ fontSize: 14, fontWeight: 500 }}>{r.name}</span>
                        <span className="fz-meta">{r.slot
                          ? t("fz.bar.league_d_slot", { label: r.format_label || t("fz.fmt.custom.label"), teams: r.teams, slot: r.slot })
                          : t("fz.bar.league_d", { label: r.format_label || t("fz.fmt.custom.label"), teams: r.teams })}</span>
                      </span>
                      <span className="fz-num" style={{ fontSize: 16, flexShrink: 0 }}>{r.grade || fmtDate(new Date(r.updated_at), { month: "short", day: "numeric" })}</span>
                    </button>
                  ))}
                  {saved && rows.length === 0 && (
                    <span className="fz-sub" style={{ fontSize: 13, padding: "10px 0" }}>
                      {t(`fz.home.empty.${kind}`)}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <div className="fz-pinned"><button className="fz-gold" onClick={() => go("/draft-plan")}>{t("fz.home.plan_btn")}</button></div>
    </>
  );
}
