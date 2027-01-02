// Tasarım 5 — Draft sırasına göre plan: pick numaraların ve üç alternatif kurgu.
import { useLang } from "../../contexts/LanguageContext";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { ArchChip, ErrorNote, GOOD, BAD, Meter, ProbBar, ProjectionTag, ValidationNotice, ordinal, pct, projL } from "./ui";
import { useAsync, useFantasy, useIsPhone } from "./useFantasy";

// Plan etiket/notu sözlükte (fz.plan.l.<key> / fz.plan.n.<key>); bilinmeyen anahtar → sunucunun etiketi.
export const PLAN_KEYS = ["balanced", "punt_ft", "punt_fg", "punt_to", "punt_ast", "punt_3pm", "best_value", "low_risk", "upside"];
export const planLabel = (t, key, fallback) => (PLAN_KEYS.includes(key) ? t(`fz.plan.l.${key}`) : fallback);
const planNote = (t, key) => (PLAN_KEYS.includes(key) ? t(`fz.plan.n.${key}`) : "");
const SHOWN_ROUNDS = 6;

function risk(plan, teams) {
  const [a, b] = plan.rank_p10_p90 || [0, 0];
  const spread = (b - a) / teams;
  const l = spread < 0.3 ? "Low" : spread < 0.45 ? "Medium" : "High";
  return { l, c: l === "Low" ? GOOD : l === "High" ? BAD : "var(--text-primary)" };   // l: İngilizce anahtar (fz.dp.risk.<l>)
}

function RoundRow({ r, players, compact }) {
  const { t: tt } = useLang();
  const [t, ...backups] = r.targets;
  const pl = players[String(t?.player_id)];
  return (
    <div className="fz-row" style={{ display: "flex", flexDirection: "column", gap: 6, padding: "12px 0" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 8, minWidth: 0, ...(compact ? { flexDirection: "column", gap: 2 } : {}) }}>
          <span className="fz-meta" style={{ whiteSpace: "nowrap" }}>{tt("fz.dp.round_pick", { r: r.round, pre: compact ? tt("fz.dp.pick_word") : "", p: r.pick })}</span>
          <span style={{ fontSize: compact ? 15 : 14, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{pl?.name || "—"}</span>
        </div>
        <Meter p={t?.available} />
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 6, minWidth: 0 }}>
        {!compact && <ArchChip arch={pl?.archetype} />}
        <span className="fz-meta" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {backups.length ? tt("fz.dp.backups", { names: backups.map((b) => players[String(b.player_id)]?.name).filter(Boolean).join(", ") }) : tt("fz.dp.no_backup")}
        </span>
      </div>
    </div>
  );
}

function planSummary(pl, data, t, lang) {
  const n = pl.category_win_prob ? Object.keys(pl.category_win_prob).length : 0;
  return n
    ? t("fz.dp.sum_cats", { w: pl.expected_category_wins.toFixed(1), n, p: pct(pl.top_half_prob) })
    : t("fz.dp.sum_rank", { o: ordinal(Math.round(pl.expected_rank), lang), t: data.teams, p: pct(pl.top_half_prob) });
}

function PlanList({ plans, sel, onPick, data }) {
  const { t, lang } = useLang();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span className="fz-sub" style={{ fontSize: 13, paddingBottom: 2 }}>{t("fz.dp.builds", { n: plans.length })}</span>
      {plans.map((pl, i) => (
        <button key={pl.key} className={`fz-planrow${sel.key === pl.key ? " on" : ""}`} onClick={() => onPick(pl.key)}>
          <span className="fz-num rank">{i + 1}</span>
          <span className="body">
            <span className="t">{planLabel(t, pl.key, pl.label)}</span>
            <span className="fz-meta">{planSummary(pl, data, t, lang)}</span>
          </span>
          <span className="fz-meta">{i === 0 ? t("fz.dp.best") : pl.tied_with_best ? t("fz.dp.close") : ""}</span>
        </button>
      ))}
    </div>
  );
}

function PlanBody({ plan, data, compact }) {
  const { t, lang } = useLang();
  const [all, setAll] = useState(false);
  const rk = risk(plan, data.teams);
  const cats = plan.category_win_prob ? Object.entries(plan.category_win_prob) : [];
  const rounds = all ? plan.rounds : plan.rounds.slice(0, SHOWN_ROUNDS);
  return (
    <>
      <div style={{ display: "grid", gridTemplateColumns: compact ? "repeat(3, auto)" : "1fr 1fr", gap: compact ? 24 : 10, justifyContent: "start" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <span className="fz-meta">{cats.length ? t("fz.dp.exp_cats") : t("fz.dp.exp_finish")}</span>
          <span className="fz-num" style={{ fontSize: compact ? 26 : 28, lineHeight: 1.1 }}>
            {cats.length ? <>{plan.expected_category_wins.toFixed(1)}<span style={{ fontSize: 15, color: "var(--text-muted)" }}> / {cats.length}</span></>
              : <>{ordinal(Math.round(plan.expected_rank), lang)}<span style={{ fontSize: 15, color: "var(--text-muted)" }}>{t("fz.dp.of_n", { n: data.teams })}</span></>}
          </span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <span className="fz-meta">{t("fz.dp.risk")}</span>
          <span className="fz-num" style={{ fontSize: compact ? 26 : 28, lineHeight: 1.1, color: rk.c }}>{t(`fz.dp.risk.${rk.l}`)}</span>
        </div>
        {compact && (
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <span className="fz-meta">{t("fz.dp.top_half")}</span>
            <span className="fz-num" style={{ fontSize: 26, lineHeight: 1.1 }}>{pct(plan.top_half_prob)}</span>
          </div>
        )}
      </div>
      {!compact && (
        <span className="fz-meta">
          {t("fz.dp.finishes", { a: ordinal(Math.round(plan.rank_p10_p90[0]), lang), b: ordinal(Math.round(plan.rank_p10_p90[1]), lang), p: pct(plan.top_half_prob) })}
        </span>
      )}
      {cats.length > 0 && !compact && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {cats.map(([c, p]) => <ProbBar key={c} cat={c} p={p} sm dim={plan.punt.includes(c)} />)}
        </div>
      )}
      <div style={{ display: "flex", flexDirection: "column" }}>
        {rounds.map((r) => <RoundRow key={r.round} r={r} players={data.players} compact={compact} />)}
        {plan.rounds.length > SHOWN_ROUNDS && (
          <button className="fz-link" style={{ alignSelf: "flex-start", marginTop: 12, fontSize: 12, color: "var(--text-muted)" }} onClick={() => setAll((a) => !a)}>
            {all ? t("fz.dp.show_fewer") : t("fz.dp.show_all", { a: SHOWN_ROUNDS + 1, b: plan.rounds.length })}
          </button>
        )}
      </div>
      {cats.length > 0 && compact && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span className="fz-h3" style={{ marginBottom: 4 }}>{t("fz.dp.cat_odds")}</span>
          {cats.map(([c, p]) => <ProbBar key={c} cat={c} p={p} sm dim={plan.punt.includes(c)} />)}
        </div>
      )}
    </>
  );
}

export default function FantasyDraftPlan() {
  const { t } = useLang();
  const { lang } = useLang();
  const f = useFantasy();
  const navigate = useNavigate();
  const phone = useIsPhone();
  const [selKey, setSelKey] = useState(null);
  const { data, error, loading, reload } = useAsync(
    () => fz.plans(f.apiFormat, f.apiTeams, f.s, f.projection), JSON.stringify([f.apiFormat, f.apiTeams, f.s, f.projection]));
  const plans = data?.plans || [];
  const sel = plans.find((p) => p.key === selKey) || plans[0];

  // Seçilen planı mock'a taşı: mock o planın önerilerini verir; süren mock varsa sıfırlanır.
  const mockPlan = (key) => {
    const tag = JSON.stringify([f.apiFormat, f.t, f.s]);
    try {
      sessionStorage.setItem(`fz_mockplan_${tag}`, key);
      sessionStorage.removeItem(`fz_mock_${tag}`);
    } catch { /* özel mod */ }
    navigate(`/basketball/fantasy/mock${f.query}`);
  };

  const head = (
    <div className="fz-head">
      <div className="fz-head-l">
        <p className="pa-eyebrow">{t("fz.dp.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.dp.h1", { s: f.s, t: f.t })}</h1>
        <span className="fz-sub">{t("fz.dp.sub")}</span>
        <ProjectionTag />
      </div>
      <button className="fz-btn fz-desk-only" disabled={!sel} onClick={() => mockPlan(sel.key)}>{sel ? t("fz.dp.mock_label", { label: planLabel(t, sel.key, sel.label) }) : t("fz.dp.mock_this")}</button>
    </div>
  );

  if (error && !data) return <div className="fz-page">{head}<ErrorNote error={error} onRetry={reload} what={t("fz.dp.what")} /></div>;

  return (
    <>
      <SEO title={t("fz.dp.seo_title")} description={t("fz.dp.seo_desc")} path="/basketball/fantasy/draft-plan" />
      <div className="fz-page" style={{ gap: 26 }}>
        {head}
        <ValidationNotice v={data?.validation} />
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.dp.your_picks")}</span>
          <div style={{ display: phone ? "flex" : "grid", gridTemplateColumns: `repeat(${f.picks.length}, minmax(0,1fr))`, gap: 4, overflowX: phone ? "auto" : "visible" }}>
            {f.picks.map((n, i) => (
              <div key={n} className="fz-card" style={{ padding: "8px 0", borderRadius: "var(--radius-frame)", display: "flex", flexDirection: "column", alignItems: "center", gap: 2, flexShrink: 0, width: phone ? 44 : "auto" }}>
                <span className="fz-meta">R{i + 1}</span><span className="fz-num" style={{ fontSize: phone ? 17 : 20 }}>{n}</span>
              </div>
            ))}
          </div>
        </div>

        {loading && !data && (
          <div className="fz-card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <span style={{ fontSize: 14 }}>{t("fz.dp.building", { s: f.s, extra: f.simAvailable ? t("fz.dp.on_proj", { name: projL(t, f.projection).toLowerCase() }) : "" })}</span>
            <div style={{ height: 6, borderRadius: 4, background: "var(--field)", overflow: "hidden" }}><div className="fz-skel" style={{ height: "100%" }} /></div>
            <span className="fz-meta">{f.projection !== "model" ? t("fz.dp.building_a") : t("fz.dp.building_b")}</span>
          </div>
        )}

        {data && sel && !phone && (
          <div style={{ display: "grid", gridTemplateColumns: "300px minmax(0,1fr)", gap: 20, alignItems: "start", opacity: loading ? 0.55 : 1 }}>
            <PlanList plans={plans} sel={sel} onPick={setSelKey} data={data} />
            <div className="fz-card" style={{ padding: 24, display: "flex", flexDirection: "column", gap: 18 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
                    <span className="fz-d" style={{ fontSize: 24 }}>{planLabel(t, sel.key, sel.label)}</span>
                    <span className="fz-meta">{plans[0].key === sel.key ? t("fz.dp.best_sim") : sel.tied_with_best ? t("fz.dp.close") : t("fz.dp.ranked", { i: plans.indexOf(sel) + 1, n: plans.length })}</span>
                  </div>
                  <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{planNote(t, sel.key)}</span>
                </div>
                <button className="fz-gold" onClick={() => mockPlan(sel.key)}>{t("fz.dp.mock_this")}</button>
              </div>
              <PlanBody key={sel.key} plan={sel} data={data} />
            </div>
          </div>
        )}

        {data && sel && phone && (
          <>
            <div className="fz-seg scroll" style={{ alignSelf: "stretch" }}>
              {plans.map((pl, i) => (
                <button key={pl.key} style={{ flexShrink: 0, height: 40 }} className={sel.key === pl.key ? "on" : ""} onClick={() => setSelKey(pl.key)}>{i + 1} · {planLabel(t, pl.key, pl.label)}</button>
              ))}
            </div>
            <span className="fz-sub" style={{ lineHeight: 1.45 }}>{planNote(t, sel.key)}</span>
            <PlanBody key={sel.key} plan={sel} data={data} compact />
            <button className="fz-gold" style={{ height: 54, borderRadius: "var(--radius)", fontSize: 18 }} onClick={() => mockPlan(sel.key)}>{t("fz.dp.mock_label", { label: planLabel(t, sel.key, sel.label) })}</button>
          </>
        )}

        {data && (
          <span className="fz-meta" style={{ lineHeight: 1.6 }}>
            {t("fz.dp.foot", { n: data.sims_per_plan })} {plans.every((p) => p.tied_with_best)
              ? t("fz.dp.foot_all", { n: plans.length })
              : t("fz.dp.foot_some")}
          </span>
        )}
      </div>
    </>
  );
}
