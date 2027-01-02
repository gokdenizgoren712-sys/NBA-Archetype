// Tasarım 14 — Yöntem ve doğruluk. Metin gerçek yöntemi anlatır (mockup'taki
// örnek metin modeli yanlış tarif ediyordu); rakamlar /api/fantasy/backtest'ten.
import { useState } from "react";
import PaIcon from "../../components/shell/PaIcon";
import { useLang } from "../../contexts/LanguageContext";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { useAsync, useIsPhone } from "./useFantasy";

// Metinler i18n/fantasy.*.js'de (fz.mt.<id>.h / .p<i>, fz.mt.lim.<i>); burada yalnız yapı: paragraf sayıları.
const SECTIONS = [["projections", 4], ["simulation", 7], ["trend", 2], ["gscore", 2], ["adp", 2]];
const LIMITS = 8;

const STAT_ROWS = [["PTS", "PTS"], ["REB", "REB"], ["AST", "AST"], ["STL", "STL"], ["BLK", "BLK"], ["3PM", "FG3M"],
                   ["TO", "TOV"], ["FG%", "FG%"], ["FT%", "FT%"], ["Minutes", "MIN"], ["Games", "GP"]];

export default function FantasyMethodology() {
  const { t, fmtDate } = useLang();
  const phone = useIsPhone();
  const [toc, setToc] = useState(false);
  const { data } = useAsync(() => fz.backtest(), "backtest");
  const test = data ? Object.entries(data.folds).find(([, v]) => v.role === "test") : null;
  const [season, fold] = test || [];
  const sum = data?.summary?.[season];
  const base = fold?.baseline_last_season?.FP;
  const updated = data?.generated_at ? fmtDate(new Date(data.generated_at), { month: "short", day: "numeric", year: "numeric" }) : "";

  const nav = [...SECTIONS.map(([id]) => [id, t(`fz.mt.${id}.h`)]), ["backtest", t("fz.mt.nav.backtest")], ["limits", t("fz.mt.nav.limits")]];
  const go = (id) => { document.getElementById(`fz-m-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); setToc(false); };
  const pStyle = { margin: 0, fontSize: phone ? 15 : 16, lineHeight: phone ? 1.65 : 1.7, color: "var(--fz-read)", textWrap: "pretty" };

  return (
    <>
      <SEO title={t("fz.mt.seo_title")} description={t("fz.mt.seo_desc")} path="/basketball/fantasy/methodology" />
      <div className="fz-page" style={{ maxWidth: "none", alignItems: "center", paddingTop: phone ? 22 : 40 }}>
        <div style={{ display: "grid", gridTemplateColumns: phone ? "minmax(0,1fr)" : "200px minmax(0,680px)", gap: phone ? 26 : 64, width: "100%", justifyContent: "center" }}>
          {!phone && (
            <nav style={{ position: "sticky", top: 96, alignSelf: "start", display: "flex", flexDirection: "column", gap: 2 }} aria-label={t("fz.mt.on_page")}>
              <span className="fz-meta" style={{ paddingBottom: 8 }}>{t("fz.mt.on_page")}</span>
              {nav.map(([id, l]) => (
                <button key={id} onClick={() => go(id)} style={{ height: 34, display: "flex", alignItems: "center", padding: "0 10px", borderRadius: "var(--radius)", border: 0, background: "transparent", color: "var(--text-muted)", fontSize: 14, cursor: "pointer", textAlign: "left" }}>{l}</button>
              ))}
            </nav>
          )}
          <article style={{ display: "flex", flexDirection: "column", gap: phone ? 26 : 36, minWidth: 0 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <p className="pa-eyebrow">{t("fz.mt.eyebrow")}</p>
        <h1 className="fz-h1" style={phone ? { lineHeight: 1.05 } : undefined}>{t("fz.mt.h1")}</h1>
              {updated && <span className="fz-sub" style={{ fontSize: phone ? 13 : 14 }}>{t("fz.mt.run", { d: updated })}</span>}
            </div>
            {phone && (
              <div>
                <button className="fz-card" onClick={() => setToc((x) => !x)} style={{ width: "100%", height: 48, padding: "0 14px", border: 0, color: "var(--text-primary)", display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 14 }}>
                  {t("fz.mt.on_page")} <PaIcon name="chevron" size={16} style={{ color: "var(--text-muted)" }} />
                </button>
                {toc && nav.map(([id, l]) => <button key={id} className="fz-row" onClick={() => go(id)} style={{ width: "100%", height: 44, border: 0, background: "none", color: "var(--text-primary)", textAlign: "left", fontSize: 14 }}>{l}</button>)}
              </div>
            )}
            {SECTIONS.map(([id, n]) => (
              <section key={id} id={`fz-m-${id}`} style={{ display: "flex", flexDirection: "column", gap: 12, scrollMarginTop: 80 }}>
                <h2 className="fz-d" style={{ margin: 0, fontSize: phone ? 21 : 24 }}>{t(`fz.mt.${id}.h`)}</h2>
                {Array.from({ length: n }, (_, i) => <p key={i} style={pStyle}>{t(`fz.mt.${id}.p${i}`)}</p>)}
              </section>
            ))}

            <section id="fz-m-backtest" style={{ display: "flex", flexDirection: "column", gap: 14, scrollMarginTop: 80 }}>
              <h2 className="fz-d" style={{ margin: 0, fontSize: phone ? 21 : 24 }}>{t("fz.mt.bt.h", { s: season || t("fz.mt.bt.last_season") })}</h2>
              <p style={pStyle}>
                {t("fz.mt.bt.p", { s: season || t("fz.mt.bt.the_last") })}
                {base && fold?.model?.FP ? t("fz.mt.bt.err", { m: fold.model.FP.mae.toFixed(2), b: base.mae.toFixed(2) }) : ""}
              </p>
              {sum && (
                <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr 1fr" : "repeat(3,1fr)", gap: phone ? 8 : 10 }}>
                  <div className="fz-card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 2 }}>
                    <span className="fz-meta">{t("fz.mt.bt.corr")}</span>
                    <span className="fz-num" style={{ fontSize: 30 }}>{sum.fp_corr?.toFixed(2)}</span>
                  </div>
                  <div className="fz-card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 2 }}>
                    <span className="fz-meta">{t("fz.mt.bt.band")}</span>
                    <span className="fz-num" style={{ fontSize: 30 }}>{Math.round((sum.band_coverage_out_of_sample ?? sum.band_coverage) * 100)}% <span style={{ fontSize: 14, color: "var(--text-muted)" }}>{t("fz.mt.bt.target")}</span></span>
                  </div>
                  <div className="fz-card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 2, gridColumn: phone ? "span 2" : "auto" }}>
                    <span className="fz-meta">{t("fz.mt.bt.top", { n: sum.top_n, m: sum.within_n })}</span>
                    <span className="fz-num" style={{ fontSize: 30 }}>{sum.top50_in_top75} <span style={{ fontSize: 14, color: "var(--text-muted)" }}>{t("fz.mt.bt.of", { n: sum.top_n })}</span></span>
                  </div>
                </div>
              )}
              {sum?.band_coverage_out_of_sample != null ? (
                <span className="fz-meta" style={{ lineHeight: 1.5 }}>{t("fz.mt.bt.oos")}</span>
              ) : sum?.band_coverage_in_sample && (
                <span className="fz-meta" style={{ lineHeight: 1.5 }}>{t("fz.mt.bt.ins")}</span>
              )}
              {fold && (
                <div style={{ display: "flex", flexDirection: "column" }}>
                  <div style={{ display: "grid", gridTemplateColumns: "80px minmax(0,1fr) 60px 80px", gap: 14, height: 34, alignItems: "center", boxShadow: "inset 0 -1px 0 var(--line)", fontSize: 12, color: "var(--text-muted)" }}>
                    <span>{t("fz.mt.col.stat")}</span><span>{t("fz.mt.col.corr")}</span><span style={{ textAlign: "right" }}>r</span><span style={{ textAlign: "right" }}>{t("fz.mt.col.mean")}</span>
                  </div>
                  {STAT_ROWS.filter(([, k]) => fold.model[k]?.corr != null).map(([l, k]) => {
                    const m = fold.model[k];
                    const pctStat = k === "FG%" || k === "FT%";
                    return (
                      <div key={k} className="fz-row" style={{ display: "grid", gridTemplateColumns: "80px minmax(0,1fr) 60px 80px", gap: 14, minHeight: 40, alignItems: "center" }}>
                        <span className="fz-num" style={{ fontSize: 15 }}>{l === "Minutes" || l === "Games" ? t(`fz.mt.stat.${l}`) : l}</span>
                        <div style={{ height: 6, borderRadius: 4, background: "var(--field)" }}><div style={{ height: "100%", width: `${Math.max(0, m.corr) * 100}%`, borderRadius: 4, background: "var(--text-muted)" }} /></div>
                        <span className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{m.corr.toFixed(2)}</span>
                        <span className="fz-sub" style={{ fontSize: 13, textAlign: "right" }}>{pctStat ? t("fz.mt.pts", { n: (m.mae * 100).toFixed(1) }) : m.mae.toFixed(2)}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section id="fz-m-limits" style={{ display: "flex", flexDirection: "column", gap: 12, scrollMarginTop: 80 }}>
              <h2 className="fz-d" style={{ margin: 0, fontSize: phone ? 21 : 24 }}>{t("fz.mt.lim_h")}</h2>
              {Array.from({ length: LIMITS }, (_, i) => (
                <div key={i} style={{ display: "flex", gap: 12 }}>
                  <span style={{ width: 5, height: 5, borderRadius: 4, background: "var(--text-muted)", marginTop: 11, flexShrink: 0 }} />
                  <span style={{ ...pStyle }}>{t(`fz.mt.lim.${i}`)}</span>
                </div>
              ))}
            </section>
          </article>
        </div>
      </div>
    </>
  );
}
