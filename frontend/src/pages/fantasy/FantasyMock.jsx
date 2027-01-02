// Tasarım 6 + 7 — Mock draft odası ve sonuç. Sunucu durumsuz: her adımda tüm
// pick listesi + tohum gider, botlar sıra sana gelene kadar seçer (aynı tohum
// aynı bot tahtaları). Yarım mock sekme yenilenince kaybolmasın: sessionStorage.
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { planLabel } from "./FantasyDraftPlan";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import {
  ArchChip, BAD, ErrorNote, GOOD, Meter, ProbBar, ProjectionTag, SkeletonList, ValidationNotice, fmt1, ordinal, pct,
} from "./ui";
import { pickOwner, useFantasy, useIsPhone } from "./useFantasy";

const styleLabel = (t, k) => (k === "adp" || k === "value" ? t(`fz.mk.style.${k}`) : "");
const PICK_SECONDS = 60;

function newSeed() { return Math.floor(Math.random() * 2 ** 31); }
function storeKey(f) { return `fz_mock_${JSON.stringify([f.apiFormat, f.t, f.s])}`; }
function readRun(f) {
  try { return JSON.parse(sessionStorage.getItem(storeKey(f)) || "null"); } catch { return null; }
}
// Biten draft simülatör için saklanır (aynı sekme); yeni mock başlayınca üzerine yazılır.
function writeLastMock(f, picks) {
  try { sessionStorage.setItem(`fz_lastmock_${JSON.stringify([f.apiFormat, f.t, f.s])}`, JSON.stringify({ picks })); } catch { /* özel mod */ }
}
function writeRun(f, run) {
  try { run ? sessionStorage.setItem(storeKey(f), JSON.stringify(run)) : sessionStorage.removeItem(storeKey(f)); } catch { /* özel mod */ }
}
const shortName = (n = "") => { const parts = n.split(" "); return parts.length > 1 ? `${parts[0][0]}. ${parts.slice(1).join(" ")}` : n; };

// ── Sonuç ─────────────────────────────────────────────────────────────────
function Moves({ rows, good }) {
  const { t } = useLang();
  return rows.map((m) => {
    const d = Math.round(m.value_vs_adp);
    const c = good ? GOOD : d <= -3 ? BAD : "var(--text-muted)";
    return (
      <div key={m.overall} className="fz-row" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 48 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <span style={{ fontSize: 14, fontWeight: 600 }}>{m.player.name}</span>
          <span className="fz-meta">{t("fz.mk.pick_adp", { n: m.overall, adp: Math.round(m.adp) })}</span>
        </div>
        <span className="fz-num" style={{ fontSize: 18, color: c }}>{d > 0 ? "+" : d < 0 ? "−" : "±"}{Math.abs(d)}</span>
      </div>
    );
  });
}

function Result({ f, run, grade, onAgain }) {
  const { isLoggedIn } = useAuth();
  const { t, lang, fmtNumber } = useLang();
  const navigate = useNavigate();
  const [saved, setSaved] = useState(null);
  const me = grade.me;
  const cats = me.category_win_prob ? Object.entries(me.category_win_prob) : [];
  const sortedCats = [...cats].sort((a, b) => b[1] - a[1]);
  const weak = sortedCats.filter(([, p]) => p < 0.25).map(([c]) => c);
  const build = cats.length ? (weak.length ? t("fz.mk.build.punt", { list: weak.join(" + ") }) : t("fz.mk.build.balanced")) : t("fz.mk.build.points");
  const buildSub = cats.length
    ? t("fz.mk.build.sub_cats", { strong: sortedCats.slice(0, 2).map(([c]) => c).join(", "), soft: sortedCats[sortedCats.length - 1][0] })
    : t("fz.mk.build.sub_pts", { n: fmtNumber(Math.round(me.total)) });
  const dist = me.rank_dist || [];
  const top = Math.max(...dist, 0.01);
  const playoffTeams = Math.min(6, grade.league.length);

  const save = async () => {
    try {
      const d = await fz.drafts.create({
        kind: "mock", name: t("fz.mk.save_name", { build, s: f.s }), format: f.apiFormat, teams: f.t, slot: f.s,
        state: { seed: run.seed, picks: run.picks },
        result: { grade: grade.grade, projected_rank: me.projected_rank, playoff_prob: me.playoff_prob },
      });
      setSaved(d.id);
    } catch (e) { setSaved(`error:${e.message}`); }
  };


  return (
    <div className="fz-page" style={{ gap: 34, paddingTop: 36 }}>
      <SEO title={t("fz.mk.res.seo_title")} description={t("fz.mk.res.seo_desc")} path="/basketball/fantasy/mock" />
      <div className="fz-result-top" style={{ display: "grid", gridTemplateColumns: "320px minmax(0,1fr)", gap: 48, alignItems: "center" }}>
        <div className="fz-result-grade" style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
          <span className="fz-kicker">{t("fz.mk.res.kicker")}</span>
          <span className="fz-grade">{grade.grade.replace("-", "−")}</span>
          <span className="fz-sub">{t("fz.mk.res.fmt_slot", { fmt: f.fmtInfo.label, s: f.s, t: f.t })}</span>
        </div>
        <div className="fz-cols3" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0,1fr))", gap: 12 }}>
          <div className="fz-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 4 }}>
            <span className="fz-meta">{t("fz.mk.res.finish")}</span>
            <span className="fz-num" style={{ fontSize: 36, lineHeight: 1.1 }}>{ordinal(me.projected_rank, lang)} <span style={{ fontSize: 16, color: "var(--text-muted)" }}>{t("fz.mk.res.of_t", { t: f.t })}</span></span>
            <span className="fz-meta">{me.expected_category_record ? t("fz.mk.res.record", { w: me.expected_category_record[0], l: me.expected_category_record[1] }) : t("fz.mk.res.avg_finish", { n: fmt1(me.rank_mean) })}</span>
          </div>
          <div className="fz-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 4 }}>
            <span className="fz-meta">{t("fz.mk.res.playoff", { n: playoffTeams })}</span>
            <span className="fz-num" style={{ fontSize: 36, lineHeight: 1.1 }}>{pct(me.playoff_prob)}</span>
            <span className="fz-meta">{t("fz.mk.res.playoff_sub")}</span>
          </div>
          <div className="fz-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 4 }}>
            <span className="fz-meta">{t("fz.mk.res.build")}</span>
            <span className="fz-num" style={{ fontSize: 36, lineHeight: 1.1 }}>{build}</span>
            <span className="fz-meta">{buildSub}</span>
          </div>
        </div>
      </div>

      <div className="fz-cols3" style={{ display: "grid", gridTemplateColumns: "minmax(0,1.1fr) minmax(0,1fr) minmax(0,.9fr)", gap: 40 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingBottom: 4 }}>
            <span className="fz-h2">{cats.length ? t("fz.mk.res.cat_profile") : t("fz.mk.res.your_roster")}</span>
            <span className="fz-meta">{cats.length ? t("fz.mk.res.rank_of", { t: f.t }) : ""}</span>
          </div>
          {cats.length
            ? cats.map(([c, p]) => <ProbBar key={c} cat={c} p={p} extra={ordinal(me.category_rank?.[c] ?? 0, lang)} />)
            : grade.my_roster.map((p) => (
              <div key={p.player_id} className="fz-row" style={{ display: "flex", justifyContent: "space-between", minHeight: 36, alignItems: "center" }}>
                <span style={{ fontSize: 14 }}>{p.name}</span><span className="fz-meta">{p.team}</span>
              </div>
            ))}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <span className="fz-h2">{t("fz.mk.res.where")}</span><span className="fz-meta">{t("fz.mk.res.pct_seasons")}</span>
          </div>
          <div style={{ height: 170, display: "flex", alignItems: "flex-end", gap: 5, boxShadow: "inset 0 -1px 0 var(--line)" }}>
            {dist.map((v, i) => (
              <div key={i} style={{ flex: 1, height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "flex-end", gap: 4 }}>
                <span className="fz-meta">{Math.round(v * 100)}%</span>
                <div style={{ width: "100%", height: `${(v / top) * 100}%`, borderRadius: "4px 4px 0 0",
                              background: i + 1 === me.projected_rank ? "var(--text-primary)" : i < playoffTeams ? "var(--text-muted)" : "var(--fz-faint)" }} />
              </div>
            ))}
          </div>
          <div style={{ display: "flex", gap: 5 }}>{dist.map((_, i) => <span key={i} className="fz-meta" style={{ flex: 1, textAlign: "center" }}>{i + 1}</span>)}</div>
          <span className="fz-meta">{t("fz.mk.res.places", { n: playoffTeams })}</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <span className="fz-h2" style={{ paddingBottom: 6 }}>{t("fz.mk.res.best_value")}</span>
            <Moves rows={grade.steals.filter((m) => m.value_vs_adp > 0)} good />
          </div>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <span className="fz-h2" style={{ paddingBottom: 6 }}>{t("fz.mk.res.reaches")}</span>
            <Moves rows={grade.reaches.filter((m) => m.value_vs_adp < 0).slice(0, 2)} />
          </div>
        </div>
      </div>

      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        <button className="fz-gold fz-desk-only" onClick={onAgain}>{t("fz.mk.res.again")}</button>
        <button className="fz-btn lg" onClick={() => navigate(`/basketball/fantasy/simulator${f.query}`)}>{t("fz.mk.res.simulate")}</button>
        {isLoggedIn
          ? <button className="fz-btn lg" disabled={typeof saved === "number"} onClick={save}>{typeof saved === "number" ? t("fz.mk.res.saved") : t("fz.mk.res.save")}</button>
          : <button className="fz-btn lg" onClick={() => navigate("/login")}>{t("fz.mk.res.signin_save")}</button>}
        {typeof saved === "string" && <span className="fz-err">{saved.slice(6)}</span>}
      </div>
      <ValidationNotice v={grade.validation} />
      <span className="fz-meta" style={{ lineHeight: 1.6 }}>{grade.notes?.[0]}</span>
      <div className="fz-pinned"><button className="fz-gold" onClick={onAgain}>{t("fz.mk.res.again")}</button></div>
    </div>
  );
}

// ── Aynı ekranda çok kişilik mock (2–4 kişi) ──────────────────────────────
const HUMAN_COLORS = ["#FFB11B", "#C084FC", "#60a5fa", "#f472b6"];
const SPEEDS = { slow: 900, normal: 450, fast: 150, instant: 0 };
const readSpeed = () => {
  try { const v = localStorage.getItem("fz_mock_speed"); return SPEEDS[v] !== undefined ? v : "normal"; } catch { return "normal"; }
};
function readPlan(f) {
  try { return sessionStorage.getItem(`fz_mockplan_${JSON.stringify([f.apiFormat, f.t, f.s])}`) || null; } catch { return null; }
}
function writePlan(f, key) {
  try { key ? sessionStorage.setItem(`fz_mockplan_${JSON.stringify([f.apiFormat, f.t, f.s])}`, key) : sessionStorage.removeItem(`fz_mockplan_${JSON.stringify([f.apiFormat, f.t, f.s])}`); } catch { /* özel mod */ }
}
const spreadSlot = (i, count, teams) => Math.min(teams, Math.floor(((i + 0.5) * teams) / count) + 1);

function FriendsSetup({ f, options, onStart, onCancel }) {
  const { t } = useLang();
  const [count, setCount] = useState(2);
  const [edits, setEdits] = useState({});
  const defPlan = options[0]?.key || "";
  const players = Array.from({ length: count }, (_, i) => ({
    name: t("fz.mk.fr.player_n", { n: i + 1 }), slot: spreadSlot(i, count, f.t), plan: defPlan, ...edits[i],
  }));
  const set = (i, patch) => setEdits((e) => ({ ...e, [i]: { ...e[i], ...patch } }));
  const dupe = new Set(players.map((p) => p.slot)).size !== players.length;
  return (
    <div className="fz-page" style={{ gap: 22, maxWidth: 760 }}>
      <SEO title={t("fz.mk.fr.seo_title")} description={t("fz.mk.fr.seo_desc")} path="/basketball/fantasy/mock" />
      <div className="fz-head"><div className="fz-head-l">
        <p className="pa-eyebrow">{t("fz.mk.fr.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.mk.fr.h1")}</h1>
        <span className="fz-sub">{t("fz.mk.fr.sub")}</span>
      </div></div>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span className="fz-meta">{t("fz.mk.fr.players")}</span>
        <div className="fz-seg dark">{[2, 3, 4].map((n) => <button key={n} className={count === n ? "on" : ""} onClick={() => setCount(n)}>{n}</button>)}</div>
      </div>
      <div className="fz-card" style={{ display: "flex", flexDirection: "column", gap: 12, padding: "18px 20px" }}>
        {players.map((p, i) => (
          <div key={i} style={{ display: "grid", gridTemplateColumns: "12px minmax(0,1.2fr) 110px minmax(0,1fr)", gap: 10, alignItems: "center" }}>
            <span style={{ width: 10, height: 10, borderRadius: 5, background: HUMAN_COLORS[i] }} />
            <input className="fz-input" value={p.name} maxLength={14} aria-label={t("fz.mk.fr.name_aria", { n: i + 1 })} onChange={(e) => set(i, { name: e.target.value })} />
            <select className="fz-btn sm" value={p.slot} aria-label={t("fz.mk.fr.slot_aria", { n: i + 1 })} onChange={(e) => set(i, { slot: Number(e.target.value) })}>
              {Array.from({ length: f.t }, (_, s) => s + 1).map((s) => <option key={s} value={s}>{t("fz.mk.fr.slot", { s })}</option>)}
            </select>
            <select className="fz-btn sm" value={p.plan} aria-label={t("fz.mk.fr.plan_aria", { n: i + 1 })} onChange={(e) => set(i, { plan: e.target.value })}>
              {options.map((o) => <option key={o.key} value={o.key}>{planLabel(t, o.key, o.label)}</option>)}
            </select>
          </div>
        ))}
        {dupe && <span className="fz-err">{t("fz.mk.fr.dupe")}</span>}
        <span className="fz-meta">{t("fz.mk.fr.plan_note")}</span>
      </div>
      <div style={{ display: "flex", gap: 10 }}>
        <button className="fz-gold" disabled={dupe} onClick={() => onStart(players.map((p, i) => ({ ...p, name: p.name.trim() || t("fz.mk.fr.player_n", { n: i + 1 }) })))}>{t("fz.mk.fr.start")}</button>
        <button className="fz-btn lg" onClick={onCancel}>{t("fz.mk.fr.back")}</button>
      </div>
    </div>
  );
}

function MultiResult({ f, run, state, grade, onAgain, onSetup }) {
  const { t, lang } = useLang();
  const phone = useIsPhone();
  const humans = run.humans;
  const label = (slot) => humans.find((h) => h.slot === slot)?.name || `T${slot}`;
  const colorOf = (slot) => HUMAN_COLORS[humans.findIndex((h) => h.slot === slot)] || "var(--text-muted)";
  const planOf = (h) => { const o = state.plan_options?.find((x) => x.key === h.plan); return o ? planLabel(t, o.key, o.label) : t("fz.mk.build.balanced"); };
  const rows = humans.map((h) => ({ h, l: grade.league.find((x) => x.slot === h.slot) })).sort((a, b) => a.l.projected_rank - b.l.projected_rank);
  const playoffTeams = Math.min(6, grade.league.length);
  return (
    <div className="fz-page" style={{ gap: 28, paddingTop: 30 }}>
      <SEO title={t("fz.mk.mr.seo_title")} description={t("fz.mk.mr.seo_desc")} path="/basketball/fantasy/mock" />
      <div className="fz-head"><div className="fz-head-l">
        <h1 className="fz-h1">{t("fz.mk.mr.h1")}</h1>
        <span className="fz-sub">{t("fz.mk.mr.sub", { fmt: f.fmtInfo.label, n: humans.length })}</span>
      </div></div>
      <ValidationNotice v={grade.validation} />
      <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr" : `repeat(${Math.min(humans.length, 2)}, minmax(0,1fr))`, gap: 12 }}>
        {rows.map(({ h, l }, i) => (
          <div key={h.slot} className="fz-card" style={{ padding: "18px 20px", display: "flex", alignItems: "center", gap: 18 }}>
            <span className="fz-grade" style={{ fontSize: 64, minWidth: 84 }}>{l.letter.replace("-", "−")}</span>
            <div style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0 }}>
              <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 17, fontWeight: 600 }}>
                <span style={{ width: 10, height: 10, borderRadius: 5, background: colorOf(h.slot), flexShrink: 0 }} />{h.name}
                {i === 0 && <span className="fz-meta">{t("fz.mk.mr.best")}</span>}
              </span>
              <span className="fz-meta">{t("fz.mk.mr.slot_plan", { s: h.slot, plan: planOf(h) })}</span>
              <span className="fz-sub" style={{ fontSize: 14 }}>
                {t("fz.mk.mr.projected", { o: ordinal(l.projected_rank, lang), t: f.t, p: pct(l.playoff_prob) })}
              </span>
            </div>
          </div>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr" : `repeat(${humans.length}, minmax(0,1fr))`, gap: 24 }}>
        {humans.map((h) => (
          <div key={h.slot} style={{ display: "flex", flexDirection: "column" }}>
            <span className="fz-h2" style={{ paddingBottom: 6, display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ width: 10, height: 10, borderRadius: 5, background: colorOf(h.slot) }} />{h.name}
            </span>
            {(state.human_rosters?.[String(h.slot)]?.roster || []).map((p) => (
              <div key={p.player_id} className="fz-row" style={{ display: "flex", justifyContent: "space-between", minHeight: 34, alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 14, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</span>
                <span className="fz-meta" style={{ flexShrink: 0 }}>{p.team}</span>
              </div>
            ))}
          </div>
        ))}
      </div>
      <div style={{ display: "flex", flexDirection: "column" }}>
        <span className="fz-h2" style={{ paddingBottom: 6 }}>{t("fz.mk.mr.league")}</span>
        {grade.league.map((r) => (
          <div key={r.slot} className="fz-row" style={{ display: "grid", gridTemplateColumns: "34px minmax(0,1fr) 44px 64px", alignItems: "center", minHeight: 36, gap: 8 }}>
            <span className="fz-num fz-muted" style={{ fontSize: 15 }}>{r.projected_rank}</span>
            <span style={{ fontSize: 14, color: colorOf(r.slot) === "var(--text-muted)" ? "var(--text-muted)" : "var(--text-primary)" }}>{label(r.slot)}</span>
            <span className="fz-num" style={{ fontSize: 15 }}>{r.letter.replace("-", "−")}</span>
            <span className="fz-meta" style={{ textAlign: "right" }}>{r.projected_rank <= playoffTeams ? t("fz.mk.mr.playoffs", { p: pct(r.playoff_prob) }) : pct(r.playoff_prob)}</span>
          </div>
        ))}
      </div>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button className="fz-gold" onClick={onAgain}>{t("fz.mk.mr.again")}</button>
        <button className="fz-btn lg" onClick={onSetup}>{t("fz.mk.mr.change")}</button>
      </div>
    </div>
  );
}

// ── Oda ───────────────────────────────────────────────────────────────────
export default function FantasyMock() {
  const f = useFantasy();
  const { t, tp, lang } = useLang();
  const navigate = useNavigate();
  const phone = useIsPhone();
  const [run, setRun] = useState(() => readRun(f) || { seed: newSeed(), picks: [], plan: readPlan(f), humans: null });
  const runRef = useRef(run);
  const [state, setState] = useState(null);
  const [shown, setShown] = useState(0);            // görünen pick sayısı (botların pickleri tek tek açılır)
  const [speed, setSpeedState] = useState(readSpeed);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [grade, setGrade] = useState(null);
  const [timerOn, setTimerOn] = useState(false);
  const [left, setLeft] = useState(PICK_SECONDS);
  const [fullBoard, setFullBoard] = useState(false);
  const [mTab, setMTab] = useState("avail");
  const [setup, setSetup] = useState(false);
  const [rosterView, setRosterView] = useState(null);
  const seq = useRef(0);

  const setSpeed = (v) => { setSpeedState(v); try { localStorage.setItem("fz_mock_speed", v); } catch { /* özel mod */ } };

  // cfg: animate (yeni botların pickleri tek tek gelsin), humans / plan (verilirse çalışan run'ı geçersiz kılar)
  const advance = useCallback(async (picks, seed, cfg = {}) => {
    const my = ++seq.current;
    const base = runRef.current;
    const humans = "humans" in cfg ? cfg.humans : base.humans;
    const plan = "plan" in cfg ? cfg.plan : base.plan;
    setBusy(true); setError(null);
    try {
      const body = { format: f.apiFormat, teams: f.apiTeams, slot: humans ? humans[0].slot : f.s, picks, seed, n: 20, projection: f.projection };
      if (humans) {
        body.humans = humans.map((h) => h.slot);
        body.plans = Object.fromEntries(humans.filter((h) => h.plan).map((h) => [String(h.slot), h.plan]));
      } else if (plan) body.plan = plan;
      const d = await fz.mock(body);
      if (my !== seq.current) return;
      const ids = d.picks.map((p) => p.player.player_id);
      const next = { seed, picks: ids, plan, humans };
      runRef.current = next;
      setState(d);
      setRun(next);
      setShown(cfg.animate ? picks.length : ids.length);
      writeRun(f, d.done ? null : next);
      setLeft(PICK_SECONDS);
      if (d.done) {
        if (!humans) writeLastMock(f, ids);       // simülatör son solo mock'u kaynak olarak kullanır
        const g = await fz.grade({ format: f.apiFormat, teams: f.apiTeams, slot: humans ? humans[0].slot : f.s, picks: ids, projection: f.projection });
        if (my === seq.current) setGrade(g);
      }
    } catch (e) {
      if (my === seq.current) setError(e);
    } finally {
      if (my === seq.current) setBusy(false);
    }
  }, [f]);

  // Format/takım/sıra değişince (ya da ilk açılışta) o ligin mock'unu başlat/sürdür.
  useEffect(() => {
    const saved = readRun(f);
    const fresh = saved || { seed: newSeed(), picks: [], plan: readPlan(f), humans: null };
    runRef.current = fresh;
    setRun(fresh); setGrade(null); setState(null); setSetup(false); setRosterView(null);
    advance(fresh.picks, fresh.seed, { animate: !saved || saved.picks.length === 0 });
  }, [f.apiFormat, f.t, f.s, f.projection]);   // eslint-disable-line react-hooks/exhaustive-deps

  const draft = (pid) => {
    const r = runRef.current;
    if (!busy && state && !state.done) advance([...r.picks, pid], r.seed, { animate: true });
  };
  const startRun = (patch) => {
    writeRun(f, null);
    const next = { seed: newSeed(), picks: [], plan: runRef.current.plan, humans: runRef.current.humans, ...patch };
    runRef.current = next;
    setRun(next); setGrade(null); setState(null); setSetup(false); setRosterView(null);
    advance([], next.seed, { animate: true, humans: next.humans, plan: next.plan });
  };
  const restart = () => startRun({});
  const startFriends = (players) => startRun({ humans: players, plan: null });
  const backToSolo = () => startRun({ humans: null });
  const changePlan = (key) => {
    const next = { ...runRef.current, plan: key || null };
    runRef.current = next;
    setRun(next); writeRun(f, next); writePlan(f, key || null);
    advance(next.picks, next.seed, { animate: false, plan: next.plan });
  };
  const leave = () => { writeRun(f, null); navigate("/basketball/fantasy"); };

  const recs = state?.recommendations || [];
  const total = state ? state.picks.length : 0;
  const step = SPEEDS[speed];
  const visible = step === 0 ? total : Math.min(shown, total);
  const revealing = visible < total;
  useEffect(() => {
    if (!revealing) return undefined;
    const tm = setTimeout(() => setShown((s) => Math.min(s + 1, total)), step);
    return () => clearTimeout(tm);
  }, [revealing, shown, total, step]);

  useEffect(() => {
    if (!timerOn || !state || state.done || busy || revealing) return undefined;
    if (left <= 0) { if (recs[0]) draft(recs[0].player_id); return undefined; }
    const tm = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(tm);
  }, [timerOn, left, state, busy, revealing]);   // eslint-disable-line react-hooks/exhaustive-deps

  const humans = run.humans;
  const multi = !!humans && humans.length > 1;
  if (setup && state) return <FriendsSetup f={f} options={state.plan_options || []} onStart={startFriends} onCancel={() => setSetup(false)} />;
  if (grade && !revealing) {
    return multi
      ? <MultiResult f={f} run={run} state={state} grade={grade} onAgain={restart} onSetup={() => setSetup(true)} />
      : <Result f={f} run={run} grade={grade} onAgain={restart} />;
  }
  if (error && !state) return <div className="fz-page"><ErrorNote error={error} onRetry={() => advance(run.picks, run.seed)} what={t("fz.mk.what")} /></div>;
  if (!state) return <div className="fz-page"><SkeletonList rows={8} /></div>;

  const teams = f.t;
  const rounds = f.rosterSize;
  const humanSlots = (humans || [{ slot: f.s }]).map((h) => h.slot);
  const humanIdx = (slot) => humanSlots.indexOf(slot);
  const nameOf = (slot) => (humans ? humans.find((h) => h.slot === slot)?.name : slot === f.s ? t("fz.mk.you") : null) || `T${slot}`;
  const onClock = revealing ? visible + 1 : state.on_the_clock;
  const clockSlot = onClock ? pickOwner(onClock, teams) : null;
  const yourTurn = !revealing && onClock && humanSlots.includes(clockSlot);
  const curRound = onClock ? Math.ceil(onClock / teams) : rounds;
  const seen = state.picks.slice(0, visible);
  const byOverall = Object.fromEntries(seen.map((p) => [p.overall, p]));
  const shownRounds = fullBoard ? rounds : Math.min(rounds, Math.max(3, curRound + 1));
  const rec = recs[0];
  const clock = timerOn && !revealing ? `0:${String(Math.max(0, left)).padStart(2, "0")}` : "";
  const reason = rec?.boosts?.length
    ? t(multi ? "fz.mk.reason_boost_this" : "fz.mk.reason_boost_your", { list: rec.boosts.join(t("fz.mk.and")) })
    : t(multi ? "fz.mk.reason_best_this" : "fz.mk.reason_best_your");
  const probs = state.category_prob ? Object.entries(state.category_prob) : [];
  const viewSlot = rosterView ?? (humanSlots.includes(state.on_the_clock_slot) ? state.on_the_clock_slot : humanSlots[0]);
  const hr = state.human_rosters?.[String(viewSlot)] || { roster: state.my_roster, lineup: state.lineup };
  const lineup = hr.lineup?.starters || [];
  const mine = hr.roster || [];
  const byId = Object.fromEntries(mine.map((p) => [p.player_id, p]));
  const recent = [...seen].slice(-5).reverse();
  const nextHuman = (() => {
    for (let o = visible + 1; o <= teams * rounds; o += 1) if (humanSlots.includes(pickOwner(o, teams))) return o;
    return null;
  })();
  const planName = state.plan ? planLabel(t, state.plan.key, state.plan.label) : null;
  const dotFor = (slot) => (humanIdx(slot) >= 0 && multi ? HUMAN_COLORS[humanIdx(slot)] : null);

  const recCard = revealing ? (
    <div className="fz-card" style={{ padding: phone ? 16 : 20, display: "flex", flexDirection: "column", gap: 10 }}>
      <span className="fz-meta">{t("fz.mk.watching")}</span>
      <span className="fz-d" style={{ fontSize: phone ? 20 : 22, lineHeight: 1.1 }}>{t("fz.mk.is_picking", { name: nameOf(clockSlot) })}</span>
      <span className="fz-sub" style={{ fontSize: 13 }}>
        {nextHuman ? (nextHuman === visible + 1 ? t("fz.mk.up_you", { n: nextHuman }) : t("fz.mk.up_other", { name: nameOf(pickOwner(nextHuman, teams)), n: nextHuman })) : t("fz.mk.last")}
      </span>
      <button className="fz-btn sm" style={{ alignSelf: "flex-start" }} onClick={() => setShown(total)}>{t("fz.mk.skip_human")}</button>
    </div>
  ) : rec && (
    <div className="fz-card" style={{ padding: phone ? 16 : 20, display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
        <span className="fz-meta" style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {multi && <span style={{ width: 8, height: 8, borderRadius: 4, background: dotFor(clockSlot) }} />}
          {multi ? t("fz.mk.pick_for", { name: nameOf(clockSlot) }) : t("fz.mk.our_pick")}
        </span>
        {planName && <span className="fz-meta">{t("fz.mk.plan_name", { name: planName })}</span>}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
          <span className="fz-d" style={{ fontSize: phone ? 22 : 24, lineHeight: 1 }}>{rec.player.name}</span>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span className="fz-meta">{rec.player.team} · {rec.player.eligible.join(",") || "Util"}</span><ArchChip arch={rec.player.archetype} />
          </div>
        </div>
        <span className="fz-num" style={{ fontSize: phone ? 22 : 24 }}>{fmt1(rec.player.value)}</span>
      </div>
      <span style={{ fontSize: 14, lineHeight: 1.45 }}>{reason}</span>
      {state.next_pick && <span className="fz-meta">{t("fz.mk.chance", { n: state.next_pick, p: pct(rec.available_next_pick) })}</span>}
      <ProjectionTag />
      <ValidationNotice v={state.validation} compact />
      <button className="fz-gold" style={phone ? { height: 54, borderRadius: "var(--radius)", fontSize: 18 } : undefined} disabled={busy}
        onClick={() => draft(rec.player_id)}>{t("fz.mk.draft_name", { name: shortName(rec.player.name) })}</button>
    </div>
  );

  const availList = recs.slice(1);
  const bestList = (
    <div style={{ display: "flex", flexDirection: "column", opacity: revealing ? 0.45 : 1, pointerEvents: revealing ? "none" : "auto" }}>
      {!phone && (
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingBottom: 6 }}>
          <span className="fz-h2">{t("fz.mk.best_avail")}</span><span className="fz-meta">{t("fz.mk.avail_n", { n: availList.length })}</span>
        </div>
      )}
      {!phone && (
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 44px 92px", gap: 10, alignItems: "center", height: 26, boxShadow: "inset 0 -1px 0 var(--line)", fontSize: 12, color: "var(--text-muted)" }}>
          <span>{t("fz.mk.h.player")}</span>
          <span style={{ textAlign: "right" }} title={t("fz.mk.h.value_t")}>{t("fz.mk.h.value")}</span>
          <span style={{ textAlign: "right" }} title={t("fz.mk.h.left_t")}>
            {state.next_pick ? t("fz.mk.left_at", { n: state.next_pick }) : ""}
          </span>
        </div>
      )}
      <div style={phone ? undefined : { maxHeight: 620, overflowY: "auto" }}>
        {availList.map((r) => (
          <div key={r.player_id} className="fz-row" onClick={() => !phone && draft(r.player_id)}
            style={{ display: "grid", gridTemplateColumns: phone ? "minmax(0,1fr) auto auto" : "minmax(0,1fr) 44px 92px", alignItems: "center", gap: 10, minHeight: phone ? 60 : 48, cursor: phone ? "default" : "pointer" }}
            title={phone ? undefined : t("fz.mk.draft_name", { name: r.player.name })}>
            <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
              <span style={{ fontSize: phone ? 15 : 14, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{r.player.name}</span>
              <span className="fz-meta">{r.player.team} · {r.player.eligible.join(",") || "Util"} · <span style={{ color: ARCHETYPE_COLOR[r.player.archetype] || "var(--text-muted)" }}>{r.player.archetype || "—"}</span>
                {phone && state.next_pick && <> · {t("fz.mk.left_at_lc", { n: state.next_pick })} <span style={{ color: r.available_next_pick >= 0.65 ? GOOD : r.available_next_pick < 0.35 ? BAD : "var(--text-primary)" }}>{pct(r.available_next_pick)}</span></>}</span>
            </div>
            <span className="fz-num" style={{ fontSize: 16, textAlign: "right" }}>{fmt1(r.player.value)}</span>
            {phone ? <button className="fz-btn" style={{ height: 44 }} disabled={busy} onClick={() => draft(r.player_id)}>{t("fz.mk.draft_btn")}</button>
              : state.next_pick ? (
                <div style={{ display: "flex", justifyContent: "flex-end" }}><Meter p={r.available_next_pick} width={34} /></div>
              ) : <span />}
          </div>
        ))}
      </div>
      {state.next_pick && (
        <span className="fz-meta" style={{ lineHeight: 1.5, paddingTop: 8 }}>
          {t(phone ? "fz.mk.foot_phone" : "fz.mk.foot_desk", { n: state.next_pick, who: t(multi ? "fz.mk.who_multi" : "fz.mk.who_solo") })}
        </span>
      )}
    </div>
  );

  const rosterList = (
    <div style={{ display: "flex", flexDirection: "column" }}>
      {!phone && (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, paddingBottom: 8 }}>
          <span className="fz-h2">{multi ? t("fz.mk.roster_of", { name: nameOf(viewSlot) }) : t("fz.mk.res.your_roster")}</span>
          {multi && (
            <div className="fz-seg sm dark">
              {humans.map((h, i) => (
                <button key={h.slot} className={viewSlot === h.slot ? "on" : ""} onClick={() => setRosterView(h.slot)} style={{ color: viewSlot === h.slot ? undefined : HUMAN_COLORS[i] }}>{h.name}</button>
              ))}
            </div>
          )}
        </div>
      )}
      {phone && multi && (
        <div className="fz-seg sm dark scroll" style={{ marginBottom: 8 }}>
          {humans.map((h) => <button key={h.slot} className={viewSlot === h.slot ? "on" : ""} onClick={() => setRosterView(h.slot)}>{h.name}</button>)}
        </div>
      )}
      {lineup.map((s, i) => {
        const p = s.player_id ? byId[s.player_id] : null;
        return (
          <div key={`${s.slot}-${i}`} className="fz-row" style={{ display: "grid", gridTemplateColumns: "60px minmax(0,1fr) auto", alignItems: "center", minHeight: 36 }}>
            <span className="fz-num fz-muted" style={{ fontSize: 14 }}>{s.slot}</span>
            <span style={{ fontSize: 14, color: p ? "var(--text-primary)" : "var(--text-muted)" }}>{p ? p.name : t("fz.mk.empty")}</span>
            <span className="fz-meta">{p ? `${p.team} · ${p.eligible.join(",") || "Util"}` : ""}</span>
          </div>
        );
      })}
      {Array.from({ length: Math.max(0, rounds - lineup.length) }, (_, i) => {
        const p = byId[(hr.lineup?.bench || [])[i]];
        return (
          <div key={`bn-${i}`} className="fz-row" style={{ display: "grid", gridTemplateColumns: "60px minmax(0,1fr) auto", alignItems: "center", minHeight: 36 }}>
            <span className="fz-num fz-muted" style={{ fontSize: 14 }}>{t("fz.mk.bench")}</span>
            <span style={{ fontSize: 14, color: p ? "var(--text-primary)" : "var(--text-muted)" }}>{p ? p.name : t("fz.mk.empty")}</span>
            <span className="fz-meta">{p ? `${p.team} · ${p.eligible.join(",") || "Util"}` : ""}</span>
          </div>
        );
      })}
    </div>
  );

  const board = (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, overflowX: "auto" }}>
      <div style={{ display: "grid", gridTemplateColumns: `36px repeat(${teams}, minmax(64px,1fr))`, gap: 4 }}>
        <span />
        {Array.from({ length: teams }, (_, i) => i + 1).map((tm) => {
          const isHuman = humanIdx(tm) >= 0;
          return (
            <span key={tm} title={isHuman ? nameOf(tm) : t("fz.mk.bot", { style: styleLabel(t, state.bot_styles?.[tm]) })}
              style={{ fontSize: 12, fontWeight: 600, color: isHuman ? "var(--text-primary)" : "var(--text-muted)", textAlign: "center", paddingBottom: 4, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {dotFor(tm) && <span style={{ display: "inline-block", width: 7, height: 7, borderRadius: 4, background: dotFor(tm), marginRight: 4 }} />}
              {isHuman ? nameOf(tm) : `T${tm}`}
            </span>
          );
        })}
      </div>
      {Array.from({ length: shownRounds }, (_, r) => (
        <div key={r} style={{ display: "grid", gridTemplateColumns: `36px repeat(${teams}, minmax(64px,1fr))`, gap: 4 }}>
          <span className="fz-meta" style={{ display: "flex", alignItems: "center" }}>{t("fz.mk.round_short", { n: r + 1 })}</span>
          {Array.from({ length: teams }, (_, tm) => {
            const col = tm + 1;
            // Snake: bu turda bu takımın genel pick numarası
            const overall = r % 2 === 0 ? r * teams + col : r * teams + (teams - col + 1);
            const pk = byOverall[overall];
            const isClock = overall === onClock;
            const mineCol = humanIdx(col) >= 0;
            const isNew = pk && revealing && overall === visible;
            return (
              <div key={col} className={`fz-cell${pk ? (mineCol ? " mine" : "") : isClock ? " clock" : " empty"}${isNew ? " new" : ""}`}>
                {pk && <span className="acc" style={{ background: ARCHETYPE_COLOR[pk.player.archetype] || "var(--fz-faint)" }} />}
                <span className="n" style={{ color: pk ? "var(--text-primary)" : isClock ? "var(--accent)" : "var(--text-muted)" }}>
                  {pk ? shortName(pk.player.name) : isClock ? (revealing ? t("fz.mk.picking") : t("fz.mk.on_clock")) : overall}
                </span>
                {pk && <span className="s">{pk.player.eligible.join(",") || "Util"}</span>}
              </div>
            );
          })}
        </div>
      ))}
      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 14px", marginTop: 10, alignItems: "center" }}>
        <span className="fz-meta">{t("fz.mk.bots_note")}</span>
        {rounds > shownRounds || fullBoard
          ? <button className="fz-link" style={{ fontSize: 12 }} onClick={() => setFullBoard((x) => !x)}>{fullBoard ? t("fz.mk.show_current") : t("fz.mk.show_full")}</button> : null}
      </div>
    </div>
  );

  const feed = (
    <div style={{ display: "flex", flexDirection: "column" }}>
      <span className="fz-h2" style={{ paddingBottom: 6 }}>{t("fz.mk.latest")}</span>
      {recent.length === 0 && <span className="fz-meta">{t("fz.mk.nothing")}</span>}
      {recent.map((r, i) => (
        <div key={r.overall} className="fz-row" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, minHeight: 34, opacity: i === 0 ? 1 : 0.75 }}>
          <span style={{ fontSize: 13, display: "flex", alignItems: "center", gap: 6, minWidth: 0 }}>
            <span className="fz-num fz-muted" style={{ fontSize: 13, minWidth: 22 }}>{r.overall}</span>
            <span style={{ color: dotFor(r.slot) || (humanIdx(r.slot) >= 0 ? "var(--text-primary)" : "var(--text-muted)"), whiteSpace: "nowrap" }}>{nameOf(r.slot)}</span>
            <span style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{r.player.name}</span>
          </span>
          <span className="fz-meta" style={{ flexShrink: 0 }}>{r.player.eligible.join(",") || "Util"}</span>
        </div>
      ))}
    </div>
  );

  const speedSeg = (
    <div className="fz-seg sm dark" title={t("fz.mk.speed_t")}>
      {Object.keys(SPEEDS).map((k) => <button key={k} className={speed === k ? "on" : ""} onClick={() => setSpeed(k)}>{t(`fz.mk.fr.speed.${k}`)}</button>)}
    </div>
  );

  const header = (
    <div className="fz-mockbar" style={{ height: phone ? 52 : 64, display: "flex", alignItems: "center", gap: phone ? 10 : 16, padding: phone ? "0 16px" : "0 36px", boxShadow: "inset 0 -1px 0 var(--raised)" }}>
      <span className="fz-d" style={{ fontSize: phone ? 17 : 22 }}>{onClock ? t(phone ? "fz.mk.hdr_round_short" : "fz.mk.hdr_round", { r: curRound, p: onClock }) : t("fz.mk.complete")}</span>
      {yourTurn && <span className="fz-clock">{multi ? t("fz.mk.name_pick", { name: nameOf(clockSlot) }) : phone ? t("fz.mk.on_clock_phone") : t("fz.mk.on_clock_you")}</span>}
      {revealing && <span className="fz-meta">{t(phone ? "fz.mk.picking_phone" : "fz.mk.is_picking", { name: nameOf(clockSlot) })}</span>}
      {busy && !revealing && <span className="fz-meta">{t("fz.mk.bots_picking")}</span>}
      {clock && <span className="fz-num" style={{ fontSize: phone ? 20 : 22 }}>{clock}</span>}
      <div style={{ flex: 1 }} />
      {revealing && <button className="fz-btn sm" onClick={() => setShown(total)}>{t("fz.mk.skip")}</button>}
      {!phone && (
        <>
          {speedSeg}
          {!multi && state.plan_options?.length > 0 && (
            <select className="fz-btn sm" value={state.plan?.key || state.plan_options[0].key} onChange={(e) => changePlan(e.target.value)} aria-label={t("fz.mk.plan_aria")} title={t("fz.mk.plan_aria")}>
              {state.plan_options.map((o) => <option key={o.key} value={o.key}>{t("fz.mk.plan_name", { name: planLabel(t, o.key, o.label) })}</option>)}
            </select>
          )}
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "var(--text-muted)", cursor: "pointer" }}>
            {t("fz.mk.pick_timer")}
            <input type="checkbox" checked={timerOn} onChange={(e) => { setTimerOn(e.target.checked); setLeft(PICK_SECONDS); }} style={{ accentColor: "var(--text-primary)" }} />
          </label>
          <button className="fz-btn sm" disabled={!rec || busy || revealing} onClick={() => rec && draft(rec.player_id)}>{t("fz.mk.autopick")}</button>
          <button className="fz-btn sm" onClick={() => setSetup(true)}>{multi ? t("fz.mk.change_players") : t("fz.mk.friends")}</button>
          {multi && <button className="fz-btn sm quiet fz-muted" onClick={backToSolo}>{t("fz.mk.solo")}</button>}
          <button className="fz-btn sm quiet fz-muted" onClick={leave}>{t("fz.mk.leave")}</button>
        </>
      )}
    </div>
  );

  return (
    <>
      <SEO title={t("fz.mk.seo_title")} description={t("fz.mk.seo_desc")} path="/basketball/fantasy/mock" />
      {header}
      {error && <div style={{ padding: "12px 36px" }}><ErrorNote error={error} onRetry={() => advance(run.picks, run.seed)} what={t("fz.mk.what_next")} /></div>}
      {!phone ? (
        <div style={{ padding: "22px 36px 36px", display: "grid", gridTemplateColumns: "minmax(0,1fr) 380px", gap: 28, maxWidth: 1440 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 24, minWidth: 0 }}>
            {board}
            <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", gap: 32 }}>
              {rosterList}
              <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
                {feed}
                {probs.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingBottom: 4 }}>
                      <span className="fz-h2">{t("fz.mk.live_cat")}</span><span className="fz-meta">{multi ? `${nameOf(state.on_the_clock_slot)} · ` : ""}{tp("fz.mk.n_players", state.my_roster?.length || 0)}</span>
                    </div>
                    {probs.map(([c, p]) => <ProbBar key={c} cat={c} p={p} />)}
                    <span className="fz-meta">{t("fz.mk.win_odds")}</span>
                  </div>
                )}
              </div>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
            {recCard}
            {bestList}
          </div>
        </div>
      ) : (
        <div className="fz-page" style={{ gap: 18 }}>
          {recCard}
          <div style={{ display: "flex", gap: 22, boxShadow: "inset 0 -1px 0 var(--raised)", height: 40, alignItems: "flex-end" }}>
            {[["avail", t("fz.mk.tab.avail")], ["roster", t("fz.mk.tab.roster", { a: mine.length, b: rounds })], ["board", t("fz.mk.tab.board")]].map(([k, l]) => (
              <button key={k} onClick={() => setMTab(k)}
                style={{ paddingBottom: 10, fontSize: 15, fontWeight: 500, border: 0, background: "none", cursor: "pointer",
                         color: mTab === k ? "var(--text-primary)" : "var(--text-muted)", boxShadow: mTab === k ? "inset 0 -2px 0 var(--text-primary)" : "none" }}>{l}</button>
            ))}
          </div>
          {mTab === "avail" && bestList}
          {mTab === "roster" && <>{rosterList}{probs.length > 0 && probs.map(([c, p]) => <ProbBar key={c} cat={c} p={p} sm />)}</>}
          {mTab === "board" && board}
          <div className="fz-card" style={{ padding: "14px 16px", display: "flex", flexDirection: "column", gap: 8 }}>
            {feed}
            {speedSeg}
            <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
              <button className="fz-link" onClick={() => setSetup(true)}>{multi ? t("fz.mk.change_players") : t("fz.mk.friends")}</button>
              <button className="fz-link" onClick={leave}>{t("fz.mk.leave_mock")}</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
