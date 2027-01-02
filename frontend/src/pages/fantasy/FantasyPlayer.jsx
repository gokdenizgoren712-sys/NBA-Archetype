// Tasarım 4 — Oyuncu fantezi profili: kart, projeksiyon aralıkları, kategori
// katkısı, maç dağılımı ve 2026-27 haftalık program.
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich.jsx";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../api";
import PlayerCard from "../../components/PlayerCard";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import {
  ArchChip, BAD, CatBar, ErrorNote, FLAGS, flagD, flagL, GOOD, HeatCell, LineIcon, ProjectionTag, RangeBar, SkeletonList, fmt1, projL, sgn,
} from "./ui";
const MUTED_C = "var(--text-muted)";
import { useAsync, useFantasy } from "./useFantasy";

const STATS = ["pts", "reb", "ast", "stl", "blk", "fg3m", "tov"];   // etiket: fz.pl.st.<k>
const PCTS = ["fg_pct", "ft_pct"];
const PTS_W = { pts: 1, reb: 1.2, ast: 1.5, stl: 3, blk: 3, tov: -1 };

function Histogram({ q }) {
  const { t } = useLang();
  // 41 quantile → 16 kutulu yoğunluk: her quantile aralığı kütlenin 1/40'ı.
  const lo = q[0], hi = q[40];
  const bins = 16, w = (hi - lo) / bins || 1;
  const mass = Array(bins).fill(0);
  for (let i = 0; i < 40; i += 1) {
    const a = q[i], b = q[i + 1];
    for (let k = 0; k < bins; k += 1) {
      const s = lo + k * w, e = s + w;
      const ov = Math.max(0, Math.min(b, e) - Math.max(a, s));
      mass[k] += b > a ? (ov / (b - a)) / 40 : (a >= s && a < e ? 1 / 40 : 0);
    }
  }
  const top = Math.max(...mass) || 1;
  const ceil = q[36];
  const ceilPct = ((ceil - lo) / (hi - lo || 1)) * 100;
  const tick = (i) => Math.round(lo + (i / 5) * (hi - lo));
  return (
    <>
      <div style={{ position: "relative", height: 150, display: "flex", alignItems: "flex-end", gap: 4, boxShadow: "inset 0 -1px 0 var(--line)" }}>
        {mass.map((m, i) => {
          const mid = lo + (i + 0.5) * w;
          return <div key={i} style={{ flex: 1, height: `${(m / top) * 100}%`, borderRadius: "4px 4px 0 0", background: mid >= ceil ? "var(--text-primary)" : "var(--fz-faint)" }} />;
        })}
        <div style={{ position: "absolute", top: -6, bottom: 0, left: `${ceilPct}%`, borderLeft: "1px dashed var(--text-primary)" }}>
          {/* Çizgi sağ yarıdaysa etiket solunda: dar ekranda sağa taşıyordu */}
          <span style={{ position: "absolute", top: -4, ...(ceilPct > 50 ? { right: 8 } : { left: 8 }), fontSize: 12, whiteSpace: "nowrap" }}>
            {t("fz.pl.ceiling", { v: fmt1(ceil) })}
          </span>
        </div>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between" }} className="fz-meta">
        {[0, 1, 2, 3, 4, 5].map((i) => <span key={i}>{tick(i)}</span>)}
      </div>
    </>
  );
}

export default function FantasyPlayer() {
  const { t, fmtDate } = useLang();
  const { id } = useParams();
  const f = useFantasy();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useAsync(
    () => fz.player(id, f.apiFormat, f.apiTeams, [], f.projection), JSON.stringify([id, f.apiFormat, f.apiTeams, f.projection]));
  const sim = data?.simulation;
  const mdl = data?.model;
  const [card, setCard] = useState(null);
  const p = data?.player;

  useEffect(() => {
    setCard(null);
    if (!p || p.source === "rookie_baseline") return;
    api.players({ search: p.name, limit: 5 })
      .then((d) => setCard((d.players || []).find((r) => Number(r.PLAYER_ID) === p.player_id) || (d.players || [])[0] || null))
      .catch(() => setCard(null));
  }, [p?.player_id]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (error && !data) return <div className="fz-page"><ErrorNote error={error} onRetry={reload} what={t("fz.pl.what")} /></div>;
  if (loading && !data) return <div className="fz-page"><SkeletonList rows={8} /></div>;
  if (!p) return null;

  const [rlo, rhi] = p.range_factor || [1, 1];
  const isCats = f.kind === "categories";
  const metric = f.isH2H ? "g" : "z";
  const cats = isCats ? Object.entries(p.categories || {}).map(([c, v]) => ({ c, z: v[metric] })) : [];
  const ranked = [...cats].sort((a, b) => b.z - a.z);
  const best = ranked.filter((x) => x.z > 0.3).slice(0, 3).map((x) => x.c);
  const worst = ranked.length ? ranked[ranked.length - 1] : null;
  const pos = p.eligible?.length ? p.eligible.join(",") : t("fz.util");
  const archColor = ARCHETYPE_COLOR[p.archetype] || "var(--text-muted)";
  const games = p.proj_gp_range || [];
  const po = (data.schedule || []).filter((w) => w.is_playoff).reduce((a, w) => a + w.games, 0);
  const dist = f.kind === "high_score" ? data.game_distribution?.high_score : data.game_distribution?.points;
  const distLabel = f.kind === "high_score" ? t("fz.pl.dist.hs") : t("fz.pl.dist.yahoo");
  const fpByStat = STATS.map((k) => ({ l: t(`fz.pl.st.${k}`), v: (p.per_game[k] || 0) * (PTS_W[k] || 0) })).filter((x) => x.v !== 0);
  const fpMax = Math.max(...fpByStat.map((x) => Math.abs(x.v)), 1);

  const statRows = [
    ...STATS.map((k) => {
      const v = p.per_game[k];
      return { l: t(`fz.pl.st.${k}`), v: fmt1(v), lo: v * rlo, hi: v * rhi, x: v, band: `${fmt1(v * rlo)}–${fmt1(v * rhi)}`, max: Math.max(v * rhi * 1.15, 1) };
    }),
    ...PCTS.map((k) => ({ l: t(`fz.pl.st.${k}`), v: p.per_game[k] != null ? `${(p.per_game[k] * 100).toFixed(1)}%` : "–", x: p.per_game[k], lo: null, hi: null, band: "", max: 1 })),
    { l: t("fz.pl.st.min"), v: fmt1(p.proj_mpg), x: p.proj_mpg, lo: null, hi: null, band: "", max: 42 },
  ];

  const flags = (p.flags || []).filter((k) => FLAGS[k]);
  const trendKeys = ["rising", "steady", "declining"];
  const flagText = (k) => (k === "injury_risk" ? t("fz.pl.flag.inj", { d: flagD(t, k), gp: Math.round(p.proj_gp), lo: Math.round(games[0]), hi: Math.round(games[1]) })
    : trendKeys.includes(k) && p.trend_pct != null ? t("fz.pl.flag.trend", { d: flagD(t, k), sign: p.trend_pct > 0 ? "+" : p.trend_pct < 0 ? "−" : "", n: Math.abs(p.trend_pct), note: t("fz.trend_note") }) : flagD(t, k));
  const series = data.trend_series ? Object.entries(data.trend_series) : [];

  return (
    <>
      <SEO title={t("fz.pl.seo_title", { name: p.name })} description={t("fz.pl.seo_desc", { name: p.name })} path={`/basketball/fantasy/player/${p.player_id}`} />
      <div className="fz-page">
        <button className="fz-link" style={{ alignSelf: "flex-start" }} onClick={() => navigate("/basketball/fantasy/rankings")}><LineIcon name="left" size={14} /> {t("fz.pl.back")}</button>
        <div className="fz-player" style={{ display: "grid", gridTemplateColumns: "280px minmax(0,1fr)", gap: 44 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            {card ? <PlayerCard player={{ ...card, overall_tier: card.overall_tier || "" }} rank={p.rank} />
              : (
                <div className="fz-card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <span className="fz-meta">{p.source === "rookie_baseline" ? t("fz.pl.rookie") : t("fz.pl.no_card")}</span>
                  <span className="fz-d" style={{ fontSize: 22 }}>{p.name}</span>
                  {data.rookie_baseline && (
                    <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.5 }}>
                      {data.rookie_baseline.draft_pick ? t("fz.pl.pick", { n: data.rookie_baseline.draft_pick, y: data.rookie_baseline.draft_year }) : t("fz.pl.undrafted")}
                      {t("fz.pl.proj_from", { where: data.rookie_baseline.baseline_bucket === "undrafted" ? t("fz.pl.outside") : t("fz.pl.in_range", { r: data.rookie_baseline.baseline_bucket }) })}
                    </span>
                  )}
                </div>
              )}
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <span className="fz-h3">{t("fz.pl.flags")}</span>
              {flags.map((k) => (
                <div key={k} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                  <span className={`fz-flag${FLAGS[k].bad ? " bad" : FLAGS[k].good ? " good" : ""}`} style={{ height: 22, flexShrink: 0 }}>{flagL(t, k)}</span>
                  <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{flagText(k)}</span>
                </div>
              ))}
              {!flags.length && <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.pl.no_flags")}</span>}
              {p.ctx_min_ratio != null && Math.abs(p.ctx_min_ratio - 1) >= 0.03 && (
                <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                  <span className="fz-flag" style={{ height: 22, flexShrink: 0 }}>{t("fz.pl.ctx")}</span>
                  <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>
                    {t("fz.pl.ctx_d", { r: p.ctx_min_ratio.toFixed(2) })}
                  </span>
                </div>
              )}
              {series.length > 1 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: 4 }}>
                  <span className="fz-meta">{t("fz.pl.fp36")}</span>
                  <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
                    {series.map(([s, v]) => (
                      <span key={s} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                        <span className="fz-num" style={{ fontSize: 16 }}>{fmt1(v)}</span><span className="fz-meta">{s}</span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 30, minWidth: 0 }}>
            <div className="fz-head">
              <div className="fz-head-l" style={{ gap: 8 }}>
                <p className="pa-eyebrow">{[t("fz.pl.eyebrow"), p.team, p.eligible?.[0]].filter(Boolean).join(" · ")}</p>
                <h1 className="fz-h1">{p.name}</h1>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span className="fz-sub">{p.team} · {pos}{p.age ? t("fz.pl.age", { n: Math.floor(p.age) }) : ""}</span>
                  <ArchChip arch={p.archetype} />
                </div>
                <ProjectionTag />
                {f.meta?.inseason_as_of && (
                  <span className="fz-meta" style={{ lineHeight: 1.5, maxWidth: 520 }}>
                    {t("fz.pl.updated", { date: fmtDate(new Date(`${f.meta.inseason_as_of}T00:00:00`), { month: "short", day: "numeric" }) })}
                    {" "}{t("fz.pl.injury_note")}
                  </span>
                )}
              </div>
              <div style={{ display: "flex", gap: 28 }}>
                {[[t("fz.pl.rank_fmt", { fmt: f.fmtInfo.short }), p.rank, "var(--text-primary)"], ["ADP", Math.round(p.adp), "var(--text-muted)"], [t("fz.pl.st.gp"), Math.round(p.proj_gp), "var(--text-primary)"]].map(([l, v, c]) => (
                  <div key={l} style={{ display: "flex", flexDirection: "column", alignItems: "flex-end" }}>
                    <span className="fz-meta">{l}</span>
                    <span className="fz-num" style={{ fontSize: 32, lineHeight: 1.1, color: c }}>{v}</span>
                  </div>
                ))}
              </div>
            </div>

            {isCats && p.archetype && (
              <div className="fz-card" style={{ padding: "18px 22px", display: "flex", gap: 18, alignItems: "flex-start", flexWrap: "wrap" }}>
                <span className="fz-d" style={{ fontSize: 16, color: archColor, whiteSpace: "nowrap" }}>
                  <span lang="en">{p.archetype}</span> <LineIcon name="right" size={14} /> {best.length ? best.join(", ") : t("fz.pl.no_standout")}
                </span>
                <span className="fz-sub" style={{ lineHeight: 1.55 }}>
                  {best.length
                    ? t("fz.pl.strongest", { list: best.join(", ").replace(/, ([^,]*)$/, t("fz.pl.and") + "$1") })
                    : t("fz.pl.close_avg")}
                  {worst && worst.z < -0.3 ? t("fz.pl.costs", { c: worst.c }) : "."}
                  {" "}{t(metric === "g" ? "fz.pl.values_g" : "fz.pl.values_z", { t: f.t })}
                </span>
              </div>
            )}

            <div className="fz-grid2" style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", gap: 40 }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                  <span className="fz-h2">{t("fz.pl.proj_game")}</span><span className="fz-meta" style={{ textAlign: "right" }}>{f.simAvailable ? t("fz.pl.view", { name: projL(t, f.projection) }) : ""}{t("fz.pl.mid80")}</span>
                </div>
                {statRows.map((s) => (
                  <div key={s.l} style={{ display: "grid", gridTemplateColumns: "110px 54px minmax(0,1fr) 92px", gap: 12, alignItems: "center", minHeight: 32 }}>
                    <span className="fz-sub" style={{ fontSize: 13 }}>{s.l}</span>
                    <span className="fz-num" style={{ fontSize: 17, textAlign: "right" }}>{s.v}</span>
                    <RangeBar lo={s.lo} hi={s.hi} v={s.x} min={0} max={s.max} />
                    <span className="fz-meta" style={{ textAlign: "right" }}>{s.band}</span>
                  </div>
                ))}
                <span className="fz-meta">{t("fz.pl.games_range", { gp: Math.round(p.proj_gp), lo: Math.round(games[0]), hi: Math.round(games[1]) })}</span>
                {sim && mdl && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 18 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
                      <span className="fz-h2">{t("fz.pl.ms")}</span>
                      <span className="fz-meta">{t("fz.pl.ms_both")}</span>
                    </div>
                    <div className="fz-msgrid" role="table" aria-label={t("fz.pl.ms_aria")} style={{ display: "grid", gridTemplateColumns: "104px 56px 84px 56px minmax(0,1fr)", gap: "8px 10px", alignItems: "center" }}>
                      <span /><span className="fz-meta" style={{ textAlign: "right" }}>{t("fz.pl.model")}</span><span className="fz-meta" style={{ textAlign: "right" }}>{t("fz.pl.sim")}</span>
                      <span className="fz-meta" style={{ textAlign: "right" }}>{t("fz.pl.gap")}</span>
                      <span className="fz-meta" style={{ textAlign: "right" }} title={t("fz.pl.mid80_t")}>{t("fz.pl.mid80_h")}</span>
                      {[[t("fz.pl.st.fp"), mdl.fp, sim.fp.mean, `${fmt1(sim.fp.p10)}–${fmt1(sim.fp.p90)}`, 1, false], [t("fz.pl.st.min"), mdl.mpg, sim.mpg, "", 1, false], [t("fz.pl.st.gp"), mdl.gp, sim.gp, "", 0, false],
                        ...STATS.map((k) => [t(`fz.pl.st.${k}`), mdl.per_game[k], sim.per_game[k].mean, `${fmt1(sim.per_game[k].p10)}–${fmt1(sim.per_game[k].p90)}`, 1, k === "tov"])].map(([l, m, v, r, nd, inv]) => {
                        const d = v - m;
                        const good = inv ? d < 0 : d > 0;
                        return [
                          <span key={`${l}l`} className="fz-sub" style={{ fontSize: 13 }}>{l}</span>,
                          <span key={`${l}m`} className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{fmt1(m, nd)}</span>,
                          <span key={`${l}s`} className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{fmt1(v, nd)}</span>,
                          <span key={`${l}d`} className="fz-num" style={{ fontSize: 13, textAlign: "right", color: Math.abs(d) < 0.05 ? MUTED_C : good ? GOOD : BAD }}>{Math.abs(d) < 0.05 ? "–" : sgn(d, nd)}</span>,
                          <span key={`${l}r`} className="fz-meta" style={{ textAlign: "right" }}>{r}</span>,
                        ];
                      })}
                    </div>
                    <span className="fz-meta" style={{ lineHeight: 1.5 }}>
                      {t("fz.pl.ms_note")} {Math.abs(sim.fp.mean - mdl.fp) >= (f.meta?.disagree_fp ?? 2)
                        ? t(sim.fp.mean > mdl.fp ? "fz.pl.ms_more" : "fz.pl.ms_less")
                        : t("fz.pl.ms_agree")}
                    </span>
                  </div>
                )}
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {isCats ? (
                  <>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                      <span className="fz-h2">{t("fz.pl.cat_contrib")}</span><span className="fz-meta">{t("fz.pl.sd_vs", { t: f.t })}</span>
                    </div>
                    {cats.map(({ c, z }) => <CatBar key={c} cat={c} z={z} />)}
                  </>
                ) : (
                  <>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                      <span className="fz-h2">{t("fz.pl.pts_by_stat")}</span><span className="fz-meta">{t("fz.pl.per_game", { v: fmt1(p.fp_game) })}</span>
                    </div>
                    {fpByStat.map((x) => (
                      <div key={x.l} className="fz-cbar" style={{ gridTemplateColumns: "90px minmax(0,1fr) 44px" }}>
                        <span className="c" style={{ fontSize: 13, fontFamily: "inherit", fontWeight: 400 }}>{x.l}</span>
                        <div className="fz-track"><span className="fill" style={{ left: 0, width: `${(Math.abs(x.v) / fpMax) * 100}%`, background: x.v >= 0 ? "var(--good)" : "var(--danger)" }} /></div>
                        <span className="v">{fmt1(x.v)}</span>
                      </div>
                    ))}
                  </>
                )}
              </div>
            </div>

            {dist && (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
                  <span className="fz-h2">{t("fz.pl.spread")}</span>
                  <span className="fz-meta">{t("fz.pl.spread_meta", { label: distLabel, m: fmt1(dist[20]) })}</span>
                </div>
                <Histogram q={dist} />
              </div>
            )}

            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
                <span className="fz-h2">{t("fz.pl.schedule")}</span>
                <span className="fz-meta">{rich(t("fz.pl.playoffs"), { n: <span style={{ color: "var(--text-primary)" }}>{t("fz.pl.games_n", { n: po })}</span> })}</span>
              </div>
              <div className="fz-weeks" style={{ display: "grid", gridTemplateColumns: "repeat(24, minmax(0,1fr))", gap: 4 }}>
                {(data.schedule || []).map((w) => (
                  <div key={w.week} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
                    <div style={{ width: "100%", borderRadius: 4, boxShadow: w.is_playoff ? "0 0 0 1px var(--text-muted)" : "none" }}>
                      <HeatCell w={{ ...w, pending_expected: w.games_expected - w.games }} height={36} />
                    </div>
                    <span className="fz-meta">{w.week}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
