// Tasarım 11 — Bu hafta: rakibe karşı eşleşme (kategori / puan), High Score haftalık kadro ve streamer listesi.
// Sunucu (Faz 4): aynı sezon simülasyonundan tek hafta; serbest oyuncu = ligdeki hiçbir kadroda olmayan havuz oyuncusu.
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import RosterSourceBar from "./RosterSourceBar";
import { BAD, ErrorNote, GOOD, LineIcon, SkeletonList, TeamSimLabel, ValidationNotice, WarmupNote, fmt1, pct } from "./ui";
import { useAsync, useFantasy, useIsPhone } from "./useFantasy";
import { useRosterSource } from "./useRosterSource";

const SIMS = 300;
const SEED = 3;
const LEAGUE_SEED = 1;
const heat = (p) => {
  const i = Math.min(Math.abs(p - 0.5) / 0.4, 1);
  return `color-mix(in srgb, var(${p >= 0.5 ? "--good" : "--danger"}) ${Math.round((0.08 + 0.3 * i) * 100)}%, transparent)`;
};
const showCat = (c, v) => (c === "FG%" || c === "FT%" ? v.toFixed(3).replace(/^0/, "") : Math.round(v));

function MatchupCard({ a, kind, phone, opp }) {
  const { t, fmtNumber } = useLang();
  const m = a.matchup;
  const cats = m.categories || [];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <span className="fz-meta">{t("fz.wk.matchup")}</span>
          <span className="fz-d" style={{ fontSize: 22 }}>{t("fz.wk.you_vs", { n: opp })}</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 2, alignItems: "flex-end" }}>
          <span className="fz-meta">{kind === "categories" ? t("fz.wk.exp_cats") : t("fz.wk.exp_points")}</span>
          <span className="fz-num" style={{ fontSize: 26, color: "var(--you-text)" }}>
            {kind === "categories" ? m.exp_cats[0].toFixed(1) : fmtNumber(Math.round(m.exp_points[0]))}
            <span style={{ color: "var(--opp)", fontSize: 18 }}> – {kind === "categories" ? m.exp_cats[1].toFixed(1) : fmtNumber(Math.round(m.exp_points[1]))}</span>
          </span>
        </div>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
        <span className="fz-muted">{t("fz.wk.your_games")} <span className="fz-num" style={{ color: "var(--you-text)", fontSize: 15 }}>{a.games[0].toFixed(0)}</span> · {t("fz.wk.theirs")} <span className="fz-num" style={{ color: "var(--opp)", fontSize: 15 }}>{a.games[1].toFixed(0)}</span></span>
        <span className="fz-muted">{t("fz.wk.win_week")} <span className="fz-num" style={{ color: m.win_prob >= 0.5 ? GOOD : BAD, fontSize: 15 }}>{pct(m.win_prob)}</span></span>
      </div>
      {cats.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
          <div style={{ display: "grid", gridTemplateColumns: `52px repeat(2, minmax(0,1fr)) ${phone ? 64 : 110}px`, gap: 10, fontSize: 12, color: "var(--text-muted)", paddingBottom: 2 }}>
            <span /><span style={{ textAlign: "right", color: "var(--you-text)" }}>{t("fz.wk.you")}</span><span style={{ textAlign: "right", color: "var(--opp)" }}>{t("fz.wk.team", { n: opp })}</span><span style={{ textAlign: "right" }}>{t("fz.wk.win_odds")}</span>
          </div>
          {cats.map((c) => (
            <div key={c.cat} style={{ display: "grid", gridTemplateColumns: `52px repeat(2, minmax(0,1fr)) ${phone ? 64 : 110}px`, gap: 10, alignItems: "center", minHeight: 34 }}>
              <span className="fz-num" style={{ fontSize: 14, color: m.swing.includes(c.cat) ? "var(--accent)" : "var(--text-muted)" }}>{c.cat}</span>
              <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: "var(--you-text)" }}>{showCat(c.cat, c.me)}</span>
              <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: "var(--opp)" }}>{showCat(c.cat, c.opp)}</span>
              <div style={{ height: 26, borderRadius: 4, background: heat(c.win), display: "flex", alignItems: "center", justifyContent: "center" }}>
                <span className="fz-num" style={{ fontSize: 14 }}>{Math.round(c.win * 100)}%</span>
              </div>
            </div>
          ))}
          <span className="fz-sub" style={{ fontSize: 13, paddingTop: 8, lineHeight: 1.5 }}>
            {m.swing.length
              ? <>{t("fz.wk.swing_pre")} <span style={{ color: "var(--accent)" }}>{m.swing.join(", ")}</span>. {t("fz.wk.swing_post")}</>
              : t("fz.wk.no_swing")}
          </span>
        </div>
      )}
    </div>
  );
}

function Lineup({ a, start, setStart }) {
  const { t, fmtNumber } = useLang();
  const L = a.lineup;
  const byId = Object.fromEntries(a.players.map((p) => [p.player_id, p]));
  const ranked = [...a.players].sort((x, y) => y.ceiling - x.ceiling);
  const total = start.reduce((s, id) => s + (byId[id]?.ceiling || 0), 0);
  const gap = L.best_total - total;
  const toggle = (id) => setStart(start.includes(id) ? start.filter((x) => x !== id) : start.length < L.starters ? [...start, id] : start);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <span className="fz-h2">{t("fz.wk.lineup_title", { a: start.length, b: L.starters })}</span>
          <span className="fz-meta">{t("fz.wk.ranked")}</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
          <span className="fz-meta">{t("fz.wk.exp_score")}</span>
          <span className="fz-num" style={{ fontSize: 26 }}>{fmtNumber(Math.round(total))}</span>
        </div>
      </div>
      {gap > 0.5 ? (
        <div className="fz-notice" style={{ justifyContent: "space-between" }}>
          <span>{t("fz.wk.below_best", { n: Math.round(gap) })}</span>
          <button className="fz-btn sm light" onClick={() => setStart(L.best)}>{t("fz.wk.set_best")}</button>
        </div>
      ) : <span className="fz-meta">{t("fz.wk.is_best")}</span>}
      <div style={{ display: "grid", gridTemplateColumns: "26px minmax(0,1fr) 46px 64px 78px", gap: 8, fontSize: 12, color: "var(--text-muted)", paddingTop: 4 }}>
        <span /><span>{t("fz.wk.h.player")}</span><span style={{ textAlign: "right" }}>{t("fz.wk.h.games")}</span><span style={{ textAlign: "right" }} title={t("fz.wk.h.ceiling_t")}>{t("fz.wk.h.ceiling")}</span><span />
      </div>
      {ranked.map((p, i) => {
        const on = start.includes(p.player_id);
        return (
          <div key={p.player_id} className="fz-row" style={{ display: "grid", gridTemplateColumns: "26px minmax(0,1fr) 46px 64px 78px", gap: 8, alignItems: "center", minHeight: 48, opacity: on ? 1 : 0.6 }}>
            <span className="fz-num fz-muted" style={{ fontSize: 14 }}>{i + 1}</span>
            <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
              <span style={{ fontSize: 14, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</span>
              <span className="fz-meta">{p.team} · {p.eligible.join(",") || "Util"}</span>
            </span>
            <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: p.games >= 4 ? GOOD : "var(--text-primary)" }}>{p.games}</span>
            <span className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{fmt1(p.ceiling, 0)}</span>
            <button className={`fz-btn sm${on ? " light" : ""}`} onClick={() => toggle(p.player_id)} aria-pressed={on}>{on ? t("fz.wk.start") : t("fz.wk.bench")}</button>
          </div>
        );
      })}
      <span className="fz-meta" style={{ lineHeight: 1.5 }}>{t("fz.wk.ceil_note")}{a?.engine === "world" ? ` ${t("fz.wk.ceil_world")}` : ""}</span>
    </div>
  );
}

function Streamers({ a, kind, fourOnly, setFourOnly }) {
  const { t } = useLang();
  const rows = a.free_agents.filter((p) => !fourOnly || p.games >= 4).slice(0, 15);
  const swing = kind === "categories" ? a.matchup.swing : [];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <span className="fz-h2">{t("fz.wk.stream_title")}</span>
          <span className="fz-meta">{swing.length ? t("fz.wk.stream_sub_cats", { list: swing.join(", ") }) : t("fz.wk.stream_sub")}</span>
        </div>
        <button className={`fz-btn sm${fourOnly ? " on" : ""}`} aria-pressed={fourOnly} onClick={() => setFourOnly(!fourOnly)}>{t("fz.wk.four_only")}</button>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 46px 86px 70px", gap: 8, fontSize: 12, color: "var(--text-muted)" }}>
        <span>{t("fz.wk.h.player")}</span><span style={{ textAlign: "right" }}>{t("fz.wk.h.games")}</span>
        <span>{kind === "categories" ? t("fz.wk.helps") : ""}</span>
        <span style={{ textAlign: "right" }} title={kind === "categories" ? t("fz.wk.edge_t") : t("fz.wk.exp_t")}>{kind === "categories" ? t("fz.wk.edge") : kind === "high_score" ? t("fz.wk.h.ceiling") : t("fz.wk.exp_pts")}</span>
      </div>
      {rows.length === 0 && <span className="fz-sub" style={{ padding: "12px 0" }}>{t("fz.wk.no_fa")}</span>}
      {rows.map((p) => (
        <div key={p.player_id} className="fz-row" style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 46px 86px 70px", gap: 8, alignItems: "center", minHeight: 48 }}>
          <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
            <span style={{ fontSize: 14, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</span>
            <span className="fz-meta">{p.team} · {p.eligible.join(",") || "Util"}</span>
          </span>
          <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: p.games >= 4 ? GOOD : "var(--text-primary)" }}>{p.games}</span>
          <span className="fz-meta" style={{ color: "var(--text-primary)" }}>{(p.helps || []).join(" · ")}</span>
          <span className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{kind === "categories" ? `${p.week_value > 0 ? "+" : ""}${p.week_value.toFixed(1)}` : Math.round(p.week_value)}</span>
        </div>
      ))}
      <span className="fz-meta" style={{ lineHeight: 1.5 }}>{t("fz.wk.yahoo_note")}</span>
    </div>
  );
}

export default function FantasyWeek() {
  const f = useFantasy();
  const { t, fmtDate } = useLang();
  const fmtDay = (iso) => fmtDate(new Date(`${iso}T00:00:00`), { weekday: "short", month: "short", day: "numeric" });
  const phone = useIsPhone();
  const navigate = useNavigate();
  const { isLoggedIn } = useAuth();
  const rs = useRosterSource(f, isLoggedIn);
  const { body, ctxKey } = rs;
  const sched = useAsync(() => fz.schedule(), "schedule");
  const [weekPick, setWeekPick] = useState(null);
  const [oppPick, setOppPick] = useState({ key: null, v: null });
  const [league, setLeague] = useState({ key: null, data: null, error: null });
  const [resRaw, setResRaw] = useState({ key: null, data: null, error: null });
  const [lineupRaw, setLineupRaw] = useState({ key: null, start: null });
  const [fourOnly, setFourOnly] = useState(false);
  const [tryN, setTryN] = useState(0);   // "Try again": aynı girdi, sunucu aynı tohumla yeniden hesaplar
  const seq = useRef(0);

  const weeks = sched.data?.weeks || [];
  const today = new Date().toISOString().slice(0, 10);
  const nowWeek = weeks.find((w) => w.start <= today && today <= w.end)?.week || 1;
  const maxWeek = weeks.filter((w) => w.week <= 22).length || 22;
  const week = Math.min(weekPick ?? nowWeek, maxWeek);

  useEffect(() => {
    if (!body) return undefined;
    let live = true;
    fz.leagueRosters({ ...body, league_seed: LEAGUE_SEED })
      .then((data) => { if (live) setLeague({ key: ctxKey, data, error: null }); })
      .catch((error) => { if (live) setLeague({ key: ctxKey, data: null, error }); });
    return () => { live = false; };
  }, [ctxKey]);   // eslint-disable-line react-hooks/exhaustive-deps

  const lg = league.key === ctxKey ? league : { data: null, error: null };
  const others = Object.keys(lg.data?.rosters || {}).map(Number).filter((tm) => tm !== body?.slot).sort((a, b) => a - b);
  const opp = (oppPick.key === ctxKey ? oppPick.v : null) ?? others[0] ?? null;

  const anaKey = body && opp ? JSON.stringify([ctxKey, week, opp]) : null;
  useEffect(() => {
    if (!anaKey) return undefined;
    const my = ++seq.current;
    const tm = setTimeout(async () => {
      try {
        const data = await fz.week({ ...body, league_seed: LEAGUE_SEED, week, opponent: opp, sims: SIMS, seed: SEED });
        if (my === seq.current) setResRaw({ key: anaKey, data, error: null });
      } catch (error) {
        if (my === seq.current) setResRaw({ key: anaKey, data: null, error });
      }
    }, 200);
    return () => clearTimeout(tm);
  }, [anaKey, tryN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const res = resRaw.key === anaKey ? resRaw : { data: null, error: null };
  const a = res.data;
  const kind = a?.kind;
  const start = a?.lineup ? (lineupRaw.key === anaKey && lineupRaw.start ? lineupRaw.start : a.lineup.best) : [];
  const stale = anaKey && !a && !res.error;

  const info = a?.week_info || {};
  return (
    <>
      <SEO title={t("fz.wk.seo_title")} description={t("fz.wk.seo_desc")} path="/basketball/fantasy/week" />
      <div className="fz-page" style={{ gap: 22, maxWidth: 1300 }}>
        <div className="fz-head">
          <div className="fz-head-l">
            <p className="pa-eyebrow">{t("fz.wk.eyebrow")}</p>
        <h1 className="fz-h1">{t("fz.wk.h1", { n: week })}</h1>
            <span className="fz-sub">{info.start ? `${t("fz.wk.sub_range", { a: fmtDay(info.start), b: fmtDay(info.end) })}${info.playoff ? t("fz.wk.sub_po") : ""}` : t("fz.wk.sub_none")}</span>
            <TeamSimLabel engine={a?.engine} onRetry={() => { setResRaw({ key: null, data: null, error: null }); setTryN((n) => n + 1); }} />
            {f.meta?.inseason_as_of && <span className="fz-meta">{t("fz.wk.updated", { d: fmtDate(new Date(`${f.meta.inseason_as_of}T00:00:00`), { month: "short", day: "numeric" }) })}</span>}
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button className="fz-btn sm" disabled={week <= 1} onClick={() => setWeekPick(week - 1)} aria-label={t("fz.wk.prev")}><LineIcon name="left" /></button>
            <select className="fz-btn sm" value={week} onChange={(e) => setWeekPick(Number(e.target.value))} aria-label={t("fz.wk.week_aria")}>
              {Array.from({ length: maxWeek }, (_, i) => i + 1).map((w) => <option key={w} value={w}>{t("fz.wk.week_n", { n: w })}</option>)}
            </select>
            <button className="fz-btn sm" disabled={week >= maxWeek} onClick={() => setWeekPick(week + 1)} aria-label={t("fz.wk.next")}><LineIcon name="right" /></button>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
          <RosterSourceBar rs={rs} scope={false} />
          {others.length > 0 && (
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="fz-meta">{t("fz.wk.opponent")}</span>
              <select className="fz-btn sm" value={opp ?? ""} aria-label={t("fz.wk.opponent")} onChange={(e) => setOppPick({ key: ctxKey, v: Number(e.target.value) })}>
                {others.map((tm) => <option key={tm} value={tm}>{t("fz.wk.team", { n: tm })}</option>)}
              </select>
            </div>
          )}
        </div>
        {rs.error && <ErrorNote error={rs.error} what={t("fz.wk.what_draft")} />}

        {!body && (
          <div className="fz-card" style={{ padding: "26px 24px", display: "flex", flexDirection: "column", gap: 12, alignItems: "flex-start" }}>
            <span className="fz-h2">{t("fz.wk.no_roster")}</span>
            <span className="fz-sub" style={{ maxWidth: 560, lineHeight: 1.55 }}>{t("fz.wk.no_roster_d")}</span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="fz-btn light" onClick={() => navigate(`/basketball/fantasy/mock${f.query}`)}>{t("fz.wk.start_mock")}</button>
              <button className="fz-btn" onClick={() => navigate(`/basketball/fantasy/assistant${f.query}`)}>{t("fz.wk.open_assistant")}</button>
            </div>
          </div>
        )}
        {lg.error && <ErrorNote error={lg.error} what={t("fz.wk.what_rosters")} />}
        {res.error && <ErrorNote error={res.error} what={t("fz.wk.what_week")} />}
        {(stale || (body && !lg.data && !lg.error)) && <SkeletonList rows={6} height={44} />}
        <WarmupNote active={!!stale} />
        <ValidationNotice v={a?.validation} />

        {a && (
          <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr" : "minmax(0,1.15fr) minmax(0,1fr)", gap: phone ? 26 : 40, alignItems: "start" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
              <MatchupCard a={a} kind={kind} phone={phone} opp={opp} />
              {kind === "high_score" && (
                <Lineup a={a} start={start} setStart={(s) => setLineupRaw({ key: anaKey, start: s })} />
              )}
            </div>
            <Streamers a={a} kind={kind} fourOnly={fourOnly} setFourOnly={setFourOnly} />
          </div>
        )}
      </div>
    </>
  );
}
