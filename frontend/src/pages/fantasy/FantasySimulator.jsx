// Tasarım 9 — sezon simülatörü. Draft edilen kadroyu 2026-27 fikstürüyle hafta hafta oynatır.
// Sunucu hesaplar (numpy, Faz 3); istek partilere bölünür: ilerleme çubuğu canlı güncellenir,
// İptal o ana kadarki kısmi sonucu korur. Tasarımdan bilinçli sapma: "Runs on your device" yerine
// sunucu, sezon sayıları 500 / 1,000 / 2,000 (10,000 sezon sunucuda ~1 dk sürerdi).
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { BAD, ErrorNote, SkeletonList, TeamSimLabel, ValidationNotice, WarmupNote, ordinal } from "./ui";
import RosterSourceBar from "./RosterSourceBar";
import { useFantasy, useIsPhone } from "./useFantasy";
import { useRosterSource } from "./useRosterSource";

const COUNTS = [500, 1000, 2000];
const BATCH = 250;
const pctText = (p) => `${Math.round(p * 100)}%`;

/** sims-ağırlıklı birleştirme: yeni parti eskisiyle ortalanır (ortalamalar ve olasılıklar). */
function merge(a, b) {
  if (!a) return b;
  const wa = a.sims, wb = b.sims, w = wa + wb;
  const mix = (x, y) => (x * wa + y * wb) / w;
  const arr = (x, y) => x.map((v, i) => mix(v, y[i]));
  const weekly = a.me.weekly.map((wk, i) => {
    const o = b.me.weekly[i];
    return {
      ...wk, games: mix(wk.games, o.games), win_prob: mix(wk.win_prob, o.win_prob), league_games: mix(wk.league_games, o.league_games),
      ...(wk.cats_won != null ? { cats_won: mix(wk.cats_won, o.cats_won), cat_win: arr(wk.cat_win, o.cat_win), league_cats_won: mix(wk.league_cats_won, o.league_cats_won) } : {}),
    };
  });
  return {
    ...b, sims: w,
    me: {
      ...b.me, rank_dist: arr(a.me.rank_dist, b.me.rank_dist), playoff_prob: mix(a.me.playoff_prob, b.me.playoff_prob),
      champion_prob: mix(a.me.champion_prob, b.me.champion_prob), expected_wins: mix(a.me.expected_wins, b.me.expected_wins),
      ...(a.me.category_wins_per_week != null ? { category_wins_per_week: mix(a.me.category_wins_per_week, b.me.category_wins_per_week) } : {}),
      weekly,
    },
  };
}

function heat(p) {
  const i = Math.min(Math.abs(p - 0.5) / 0.35, 1);
  return `color-mix(in srgb, var(${p >= 0.5 ? "--good" : "--danger"}) ${Math.round((0.08 + 0.32 * i) * 100)}%, transparent)`;
}

function Distribution({ dist, playoffTeams }) {
  const { t } = useLang();
  const top = Math.max(...dist, 0.01);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <span className="fz-h2">{t("fz.sim.dist")}</span><span className="fz-meta">{t("fz.sim.pct_seasons")}</span>
      </div>
      <div style={{ height: 150, display: "flex", alignItems: "flex-end", gap: 5, boxShadow: "inset 0 -1px 0 var(--line)" }}>
        {dist.map((v, i) => (
          <div key={i} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "flex-end", gap: 4, height: "100%" }}>
            <span className="fz-meta">{v >= 0.005 ? Math.round(v * 100) : ""}</span>
            <div style={{ width: "100%", height: `${Math.max((v / top) * 100 * 0.78, v > 0 ? 2 : 0)}%`, borderRadius: "4px 4px 0 0", background: i < playoffTeams ? "var(--text-primary)" : "var(--fz-faint)" }} />
          </div>
        ))}
      </div>
      <div style={{ display: "flex", gap: 5 }}>
        {dist.map((_, i) => <span key={i} className="fz-meta" style={{ flex: 1, textAlign: "center" }}>{i + 1}</span>)}
      </div>
    </div>
  );
}

function WeekGrid({ agg, phone }) {
  const { t } = useLang();
  const cats = agg.categories || [];
  const weekly = agg.me.weekly;
  const poFrom = weekly.findIndex((w) => w.playoff);
  const shown = phone ? weekly.slice(Math.max(poFrom, 0)) : weekly;
  const cols = `${phone ? 44 : 48}px repeat(${shown.length}, minmax(0,1fr)) ${phone ? 44 : 56}px`;
  const rows = cats.length
    ? cats.map((c, i) => ({ label: c, cells: shown.map((w) => w.cat_win[i]) }))
    : [{ label: t("fz.sim.win"), cells: shown.map((w) => w.win_prob) }];
  const avg = (xs) => xs.reduce((a, b) => a + b, 0) / (xs.length || 1);
  const allRows = cats.length ? cats.map((_, i) => weekly.map((w) => w.cat_win[i])) : [weekly.map((w) => w.win_prob)];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap", paddingBottom: 6 }}>
        <span className="fz-h2">{phone ? (cats.length ? t("fz.sim.grid.po_cat") : t("fz.sim.grid.po_win")) : cats.length ? t("fz.sim.grid.cat") : t("fz.sim.grid.match")}</span>
        <span className="fz-meta">
          {cats.length ? t("fz.sim.grid.sub_cat") : t("fz.sim.grid.sub_match")}
          {weekly.some((w) => w.playoff) ? ` · ${t("fz.sim.grid.playoffs", { a: weekly.find((w) => w.playoff).week, b: weekly[weekly.length - 1].week })}` : ""}
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: cols, gap: 3 }}>
        <span />{shown.map((w) => <span key={w.week} style={{ fontSize: 12, fontWeight: 600, textAlign: "center", color: w.playoff ? "var(--text-primary)" : "var(--text-muted)" }}>{w.week}</span>)}
        <span className="fz-meta" style={{ textAlign: "right" }}>{agg.scope?.mode === "rest" ? t("fz.sim.rest") : t("fz.sim.season")}</span>
      </div>
      {rows.map((r, ri) => (
        <div key={r.label} style={{ display: "grid", gridTemplateColumns: cols, gap: 3 }}>
          <span className="fz-num" style={{ fontSize: 14, color: "var(--text-muted)", display: "flex", alignItems: "center" }}>{r.label}</span>
          {r.cells.map((p, i) => (
            <div key={i} style={{ height: phone ? 34 : 30, borderRadius: 4, background: heat(p), display: "flex", alignItems: "center", justifyContent: "center" }}>
              <span className="fz-num" style={{ fontSize: 13 }}>{Math.round(p * 100)}</span>
            </div>
          ))}
          <span className="fz-num" style={{ fontSize: 15, textAlign: "right", display: "flex", alignItems: "center", justifyContent: "flex-end" }}>{Math.round(avg(allRows[ri]) * 100)}%</span>
        </div>
      ))}
      {cats.length > 0 && !phone && (
        <div style={{ display: "grid", gridTemplateColumns: cols, gap: 3, paddingTop: 6, boxShadow: "inset 0 1px 0 var(--line)", marginTop: 4 }}>
          <span className="fz-meta" style={{ display: "flex", alignItems: "center" }}>{t("fz.sim.exp")}</span>
          {shown.map((w) => (
            <span key={w.week} className="fz-num" style={{ fontSize: 13, textAlign: "center", paddingTop: 6, color: w.cats_won >= cats.length / 2 + 0.5 ? "var(--text-primary)" : w.cats_won < cats.length / 2 ? BAD : "var(--text-muted)" }}>{w.cats_won.toFixed(1)}</span>
          ))}
          <span />
        </div>
      )}
      {phone && <span className="fz-meta">{t("fz.sim.grid.phone", { n: weekly.length })}</span>}
    </div>
  );
}

function GamesChart({ weekly }) {
  const { t } = useLang();
  const max = Math.max(...weekly.map((w) => Math.max(w.games, w.league_games)), 1);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
        <span className="fz-h2">{t("fz.sim.games.title")}</span>
        <span className="fz-meta">{t("fz.sim.games.sub")}</span>
      </div>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 110 }}>
        {weekly.map((w) => (
          <div key={w.week} title={t("fz.sim.games.tip", { w: w.week, g: w.games.toFixed(1), l: w.league_games.toFixed(1) })}
            style={{ flex: 1, position: "relative", height: "100%", display: "flex", alignItems: "flex-end" }}>
            <div style={{ width: "100%", height: `${(w.games / max) * 100}%`, background: w.playoff ? "var(--text-primary)" : "var(--fz-faint)", borderRadius: "4px 4px 0 0" }} />
            <div style={{ position: "absolute", left: -1, right: -1, bottom: `${(w.league_games / max) * 100}%`, height: 2, background: "var(--accent)" }} />
          </div>
        ))}
      </div>
      <div style={{ display: "flex", gap: 4 }}>
        {weekly.map((w) => <span key={w.week} className="fz-meta" style={{ flex: 1, textAlign: "center" }}>{w.week}</span>)}
      </div>
    </div>
  );
}

function WeakWeeks({ agg }) {
  const { t } = useLang();
  const cats = (agg.categories || []).length > 0;
  const rows = [...agg.me.weekly].sort((a, b) => (cats ? a.cats_won - b.cats_won : a.win_prob - b.win_prob)).slice(0, 4).map((w) => ({
    title: t(w.playoff ? "fz.sim.weak.week_po" : "fz.sim.weak.week", { w: w.week }),
    x: cats ? w.cats_won.toFixed(1) : pctText(w.win_prob),
    why: w.games < w.league_games - 0.5 ? t("fz.sim.weak.vol", { g: Math.round(w.games), l: Math.round(w.league_games) }) : cats ? t("fz.sim.weak.cat_mix") : t("fz.sim.weak.lineup_mix"),
  }));
  return (
    <div style={{ display: "flex", flexDirection: "column" }}>
      <span className="fz-h2" style={{ paddingBottom: 6 }}>{t("fz.sim.weak.title")}</span>
      {rows.map((w) => (
        <div key={w.title} className="fz-row" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 48 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>{w.title}</span><span className="fz-meta">{w.why}</span>
          </div>
          <span className="fz-num" style={{ fontSize: 17 }}>{w.x} <span className="fz-meta" style={{ fontWeight: 600 }}>{cats ? t("fz.sim.cats_word") : t("fz.sim.win_word")}</span></span>
        </div>
      ))}
    </div>
  );
}

export default function FantasySimulator() {
  const f = useFantasy();
  const { t, lang, fmtNumber, fmtDate } = useLang();
  const fmtInt = (x) => fmtNumber(Math.round(x));
  const phone = useIsPhone();
  const navigate = useNavigate();
  const { isLoggedIn } = useAuth();
  const rs = useRosterSource(f, isLoggedIn);
  const { src, body, ctxKey } = rs;
  const [n, setN] = useState(1000);
  const [runState, setRunState] = useState({ key: null, status: "idle", agg: null, done: 0, error: null, eta: null });
  const cancelled = useRef(false);
  const runId = useRef(0);

  const cur = runState.key === ctxKey ? runState : { key: ctxKey, status: "idle", agg: null, done: 0, error: null, eta: null };
  const { status, agg, done, error, eta } = cur;
  useEffect(() => { cancelled.current = true; }, [ctxKey]);   // bağlam değişince süren koşu durur (ref, state değil)

  const run = async () => {
    if (!body) return;
    const my = ++runId.current;
    cancelled.current = false;
    const key = ctxKey;
    const put = (patch) => { if (my === runId.current) setRunState((r) => ({ ...(r.key === key ? r : { key, status: "idle", agg: null, done: 0, error: null, eta: null }), key, ...patch })); };
    put({ status: "running", agg: null, done: 0, error: null, eta: null });
    const base = Math.floor(Math.random() * 1_000_000_000);
    const batches = Math.ceil(n / BATCH);
    let acc = null, total = 0;
    const t0 = performance.now();
    try {
      for (let i = 0; i < batches && !cancelled.current; i += 1) {
        const size = Math.min(BATCH, n - i * BATCH);
        const res = await fz.simulate({ ...body, sims: Math.max(size, 20), seed: base + i });
        if (my !== runId.current || cancelled.current) break;
        acc = merge(acc, res);
        total += res.sims;
        const per = (performance.now() - t0) / (i + 1);
        put({ agg: acc, done: total, eta: Math.max(1, Math.round((per * (batches - i - 1)) / 1000)) });
      }
      put({ status: cancelled.current ? "cancelled" : "done" });
    } catch (e) {
      put({ error: e, status: acc ? "cancelled" : "idle" });
    }
  };
  const cancel = () => { cancelled.current = true; };

  const me = agg?.me;
  const median = me ? (() => { let c = 0; for (let i = 0; i < me.rank_dist.length; i += 1) { c += me.rank_dist[i]; if (c >= 0.5) return i + 1; } return me.rank_dist.length; })() : null;
  const cats = agg?.categories || [];
  const label = status === "running" ? t("fz.sim.l.early", { p: Math.round((done / n) * 100) })
    : status === "cancelled" ? t("fz.sim.l.cancelled", { n: fmtInt(done) }) : agg ? t("fz.sim.l.done", { n: fmtInt(agg.sims) }) : "";

  const controls = (
    <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
      <RosterSourceBar rs={rs} />
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span className="fz-meta">{t("fz.sim.seasons")}</span>
        <div className="fz-seg dark">{COUNTS.map((c) => <button key={c} className={n === c ? "on" : ""} onClick={() => setN(c)} disabled={status === "running"}>{fmtInt(c)}</button>)}</div>
      </div>
      <div style={{ flex: 1 }} />
      {status !== "running" && <button className="fz-gold" disabled={!body} onClick={run}>{agg ? t("fz.sim.run_again") : t("fz.sim.run")}</button>}
    </div>
  );

  return (
    <>
      <SEO title={t("fz.sim.seo_title")} description={t("fz.sim.seo_desc")} path="/basketball/fantasy/simulator" />
      <div className="fz-page" style={{ gap: 26, maxWidth: 1400 }}>
        <div className="fz-head">
          <div className="fz-head-l">
            <p className="pa-eyebrow">{t("fz.sim.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.sim.h1")}</h1>
            <span className="fz-sub">
              {rs.inSeason && rs.scope === "rest"
                ? t("fz.sim.sub_rest", { w: rs.restFrom })
                : t("fz.sim.sub_full")}
            </span>
            <TeamSimLabel engine={agg?.engine} onRetry={status === "running" ? undefined : run} />
            {rs.inSeason && rs.scope === "full" && <span className="fz-meta">{t("fz.sim.full_note")}</span>}
            {f.meta?.inseason_as_of && <span className="fz-meta">{t("fz.sim.updated", { d: fmtDate(new Date(`${f.meta.inseason_as_of}T00:00:00`), { month: "short", day: "numeric" }) })}</span>}
          </div>
        </div>
        {controls}
        <ValidationNotice v={agg?.validation} />
        {agg?.scope?.mode === "rest" && (
          <span className="fz-meta" style={{ lineHeight: 1.6, maxWidth: 760 }}>
            {t("fz.sim.rest_note_1", { a: agg.scope.from_week, b: agg.me.weekly.filter((w) => !w.playoff).slice(-1)[0]?.week, n: agg.scope.regular_weeks_left })}
            {" "}{agg.records_used ? t("fz.sim.rest_records") : t("fz.sim.rest_no_records")}
            {" "}{t("fz.sim.rest_inj")}
          </span>
        )}

        {status === "running" && (
          <div className="fz-card" style={{ display: "flex", flexDirection: "column", gap: 10, padding: "16px 20px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
              <span style={{ fontSize: 14 }}>{t("fz.sim.running")}</span>
              <span className="fz-num" style={{ fontSize: 16 }}>{fmtInt(done)} <span style={{ color: "var(--text-muted)" }}>/ {fmtInt(n)}</span></span>
            </div>
            <div style={{ height: 6, borderRadius: 4, background: "var(--field)", overflow: "hidden" }}>
              <div style={{ width: `${(done / n) * 100}%`, height: "100%", background: "var(--text-primary)", transition: "width .2s" }} />
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <span className="fz-meta">{eta ? t("fz.sim.on_servers_eta", { s: eta }) : t("fz.sim.on_servers")}</span>
              <button className="fz-btn sm" onClick={cancel}>{t("fz.sim.cancel")}</button>
            </div>
            <WarmupNote active={done === 0} />
          </div>
        )}
        {error && <ErrorNote error={error} onRetry={run} what={t("fz.sim.what")} />}

        {!agg && status !== "running" && !error && (
          <div className="fz-card" style={{ padding: "26px 24px", display: "flex", flexDirection: "column", gap: 12, alignItems: "flex-start" }}>
            <span className="fz-h2">{body ? t("fz.sim.ready") : t("fz.sim.no_roster")}</span>
            <span className="fz-sub" style={{ lineHeight: 1.55, maxWidth: 560 }}>
              {body
                ? t("fz.sim.ready_d")
                : t("fz.sim.no_roster_d")}
            </span>
            {!body && (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button className="fz-btn light" onClick={() => navigate(`/basketball/fantasy/mock${f.query}`)}>{t("fz.sim.start_mock")}</button>
                <button className="fz-btn" onClick={() => navigate(`/basketball/fantasy/assistant${f.query}`)}>{t("fz.sim.open_assistant")}</button>
              </div>
            )}
          </div>
        )}

        {agg && me && (
          <>
            <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr" : "260px minmax(0,1fr) minmax(0,1fr)", gap: phone ? 26 : 40, alignItems: "start" }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.sim.playoff_odds", { n: agg.playoff_teams, t: agg.teams })}</span>
                <span className="fz-d" style={{ fontSize: phone ? 60 : 72, lineHeight: 1 }}>{pctText(me.playoff_prob)}</span>
                <span className="fz-meta">{label}</span>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 18 }}>
                  {[[t("fz.sim.title_odds"), pctText(me.champion_prob)], [t("fz.sim.median"), ordinal(median, lang)],
                    cats.length ? [t("fz.sim.cats_week"), me.category_wins_per_week.toFixed(1)] : [t("fz.sim.exp_wins"), me.expected_wins.toFixed(1)]].map(([k, v]) => (
                    <div key={k} style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                      <span className="fz-muted">{k}</span><span className="fz-num" style={{ fontSize: 16 }}>{v}</span>
                    </div>
                  ))}
                </div>
              </div>
              <Distribution dist={me.rank_dist} playoffTeams={agg.playoff_teams} />
              <WeakWeeks agg={agg} />
            </div>
            <WeekGrid agg={agg} phone={phone} />
            <GamesChart weekly={me.weekly} />
            <span className="fz-meta" style={{ lineHeight: 1.6, maxWidth: 760 }}>
              {t("fz.sim.foot_inj")}
              {f.kind === "high_score" ? ` ${t("fz.sim.foot_hs")}` : ""}
              {agg.mode === "simulated_rivals" ? ` ${t("fz.sim.foot_rivals")}` : ""}
            </span>
          </>
        )}
        {src === "saved" && isLoggedIn && rs.saved === null && <SkeletonList rows={3} height={36} />}
      </div>
    </>
  );
}
