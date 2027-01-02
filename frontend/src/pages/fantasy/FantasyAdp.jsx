// ADP vs Actual — sezon öncesi Yahoo ADP ↔ sezon başından bugüne gerçekleşen sıra ↔ güncellenmiş projeksiyon.
// Sunucu: /api/fantasy/adp-compare (api/fantasy_adp.py, hesap src/fantasy/adp_compare.py).
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import PaIcon from "../../components/shell/PaIcon";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { BAD, ErrorNote, GOOD, InfoTip, PlayerMeta, SkeletonList, fmt1 } from "./ui";
import { useLang } from "../../contexts/LanguageContext";
import { FORMATS, useAsync, useFantasy, useIsPhone } from "./useFantasy";

const PAGE = 100;
const POS = ["All", "PG", "SG", "SF", "PF", "C"];
// Metinler sözlükte: fz.adp.v.<k>.l|one|d ve fz.adp.s.<k>.l|d (burada yalnız renk).
const VERDICTS = {
  steal: { c: GOOD }, on_track: { c: "var(--text-muted)" }, bust: { c: BAD }, undrafted: { c: "var(--accent)" }, small_sample: { c: "var(--text-muted)" },
};
const SIGNALS = { sell_high: { c: "var(--accent)" }, buy_low: { c: "var(--blue-text)" } };
const SORTS = [["fz.adp.sort.draft", null], ["fz.adp.sort.steals", { key: "edge", dir: "desc" }], ["fz.adp.sort.busts", { key: "edge", dir: "asc" }],
  ["fz.adp.sort.current", { key: "std_rank", dir: "asc" }], ["fz.adp.sort.ros", { key: "ros_rank", dir: "asc" }]];
const rk = (v) => (v == null ? "–" : Math.round(v));

function diffText(p, t) {
  if (p.adp == null || p.std_rank == null) return { t: p.gp === 0 ? t("fz.adp.no_games") : "–", c: p.gp === 0 ? BAD : "var(--text-muted)" };
  const d = Math.round(p.adp - p.std_rank);
  return { t: d > 0 ? `+${d}` : d < 0 ? `−${-d}` : "±0", c: (VERDICTS[p.verdict] || {}).c || "var(--text-muted)" };
}

function VerdictChip({ p }) {
  const { t } = useLang();
  const v = VERDICTS[p.verdict];
  const s = SIGNALS[p.signal];
  return (
    <span style={{ display: "inline-flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
      {v && <span className="fz-flag" style={{ color: v.c }}>{t(`fz.adp.v.${p.verdict}.one`)}</span>}
      {s && <span className="fz-flag" style={{ color: s.c }} title={t(`fz.adp.s.${p.signal}.d`)}>{t(`fz.adp.s.${p.signal}.l`)}</span>}
      {p.cause === "availability" && <span className="fz-flag" title={t("fz.adp.missed_t")}>{t("fz.adp.missed")}</span>}
      {p.status && <span className="fz-flag bad" title={t("fz.adp.status_t")}>{p.status}</span>}
    </span>
  );
}

function SummaryCard({ k, n, on, onPick, phone }) {
  const { t } = useLang();
  const v = VERDICTS[k] || SIGNALS[k];
  const pre = VERDICTS[k] ? "v" : "s";
  return (
    <button className="fz-card" onClick={onPick} aria-pressed={on}
      style={{ padding: phone ? "10px 12px" : "14px 16px", display: "flex", flexDirection: "column", gap: 4, textAlign: "left", cursor: "pointer",
        outline: on ? `1px solid ${v.c}` : "none", background: on ? "var(--raised)" : undefined }}>
      <span className="fz-meta" style={{ color: v.c }}>{t(`fz.adp.${pre}.${k}.l`)}</span>
      <span className="fz-num" style={{ fontSize: 26 }}>{n ?? "–"}</span>
      {!phone && <span className="fz-sub" style={{ fontSize: 12, lineHeight: 1.4 }}>{t(`fz.adp.${pre}.${k}.d`)}</span>}
    </button>
  );
}

export default function FantasyAdp() {
  const f = useFantasy();
  const { t, fmtDate } = useLang();
  const fmtDay = (iso) => (iso ? fmtDate(new Date(`${iso}T00:00:00`), { month: "short", day: "numeric" }) : "");
  const phone = useIsPhone();
  const navigate = useNavigate();
  const [basis, setBasis] = useState("total");
  const [verdict, setVerdict] = useState(null);
  const [signal, setSignal] = useState(null);
  const [pos, setPos] = useState("All");
  const [q, setQ] = useState("");
  const [qDeb, setQDeb] = useState("");
  const [sort, setSort] = useState(null);
  useEffect(() => { const t = setTimeout(() => setQDeb(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  // Filtre değişince sayfa boyu baştan: limit, filtre anahtarına bağlı (effect içinde setState yok).
  const filterKey = JSON.stringify([basis, verdict, signal, pos, qDeb, sort, f.f, f.t]);
  const [lim, setLim] = useState({ k: filterKey, n: PAGE });
  const limit = lim.k === filterKey ? lim.n : PAGE;

  // Özel lig formatında en yakın hazır formatın ölçüsü kullanılır (uç nokta yalnız hazır formatları alır).
  const preset = f.isCustom ? (f.kind === "points" ? "yahoo_h2h_points" : f.kind === "high_score" ? "yahoo_high_score" : "yahoo_h2h_9cat") : f.fmtInfo.key;
  const params = { format: preset, teams: f.isCustom ? undefined : f.apiTeams, basis, verdict, signal,
    position: pos === "All" ? undefined : pos, search: qDeb || undefined, sort: sort?.key, dir: sort?.dir, limit };
  const key = JSON.stringify(params);
  const { data, error, loading, reload } = useAsync(() => fz.adpCompare(params), key);
  const fresh = data && data.limit === limit;
  const players = data?.players || [];
  const openPlayer = (p) => p.player_id && navigate(`/basketball/fantasy/player/${p.player_id}${f.query}`);

  const notStarted = error && error.status === 503;
  const cols = "minmax(0,1fr) 64px 72px 72px 72px 74px 64px minmax(150px,auto)";

  const deskRow = (p) => {
    const d = diffText(p, t);
    return (
      <div key={`${p.player_id}-${p.name}`} className="fz-tr" style={{ gridTemplateColumns: cols }} onClick={() => openPlayer(p)} role="link" tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && openPlayer(p)}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
          <span className="fz-pname">{p.name}</span><PlayerMeta p={p} />
        </div>
        <span className="fz-num fz-muted" style={{ fontSize: 15, textAlign: "right" }} title={p.adp_reliable === false ? t("fz.adp.thin", { n: p.pct_drafted }) : undefined}>
          {p.adp == null ? "–" : fmt1(p.adp)}{p.adp_reliable === false ? "*" : ""}</span>
        <span className="fz-num" style={{ fontSize: 17, textAlign: "right" }}>{rk(p.std_rank)}</span>
        <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: d.c }}>{d.t}</span>
        <span className="fz-num fz-muted" style={{ fontSize: 15, textAlign: "right" }}>{rk(p.ros_rank)}</span>
        <span className="fz-num" style={{ fontSize: 14, textAlign: "right" }} title={p.team_gp ? t("fz.adp.team_games", { gp: p.gp, tg: p.team_gp }) : undefined}>
          {p.gp}<span className="fz-muted">/{p.team_gp ?? "–"}</span></span>
        <span className="fz-num" style={{ fontSize: 14, textAlign: "right" }}>{p.mpg == null ? "–" : fmt1(p.mpg)}</span>
        <span style={{ paddingLeft: 10 }}><VerdictChip p={p} /></span>
      </div>
    );
  };

  const phoneRow = (p) => {
    const d = diffText(p, t);
    return (
      <div key={`${p.player_id}-${p.name}`} className="fz-row" style={{ display: "flex", flexDirection: "column", gap: 8, padding: "12px 0", cursor: "pointer" }} onClick={() => openPlayer(p)}>
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) auto", gap: 10, alignItems: "center" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
            <span className="fz-pname" style={{ fontSize: 15 }}>{p.name}</span><PlayerMeta p={p} />
          </div>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
            <span className="fz-num" style={{ fontSize: 20, lineHeight: 1, color: d.c }}>{d.t}</span>
            <span style={{ fontSize: 12 }} className="fz-muted">{t("fz.adp.phone_adp", { adp: p.adp == null ? "–" : Math.round(p.adp), now: rk(p.std_rank) })}</span>
          </div>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
          <VerdictChip p={p} />
          <span className="fz-meta">{t("fz.adp.phone_gp", { gp: p.gp, ros: rk(p.ros_rank) })}</span>
        </div>
      </div>
    );
  };

  const asOf = data?.as_of;
  const sub = data
    ? t("fz.adp.sub", { date: fmtDay(asOf), n: Math.round(data.team_games), snap: fmtDay(data.adp_snapshot) })
    : t("fz.adp.sub_pre");

  return (
    <>
      <SEO title={t("fz.adp.seo_title")} description={t("fz.adp.seo_desc")} path="/basketball/fantasy/adp" />
      <div className="fz-page" style={{ gap: 18 }}>
        <div className="fz-head">
          <div className="fz-head-l">
            <p className="pa-eyebrow">{t("fz.adp.eyebrow")}</p>
            <h1 className="fz-h1">{t("fz.adp.h1")}</h1>
            <span className="fz-sub">{sub}</span>
            {f.isCustom && <span className="fz-meta">{t("fz.adp.custom_note", { preset: preset.replace("yahoo_", "").replace(/_/g, " ") })}</span>}
          </div>
          <div className={`fz-seg${phone ? " scroll" : ""}`}>
            {FORMATS.map((o) => (
              <button key={o.k} className={!f.isCustom && f.f === o.k ? "on" : ""} onClick={() => f.set({ f: o.k })}>{t(`fz.fmt.${o.k}.short`)}</button>
            ))}
          </div>
        </div>

        {notStarted ? (
          <div className="fz-state">
            <span className="t">{t("fz.adp.not_ready")}</span>
            <span className="b">{t("fz.adp.not_ready_b")}</span>
            <button className="fz-btn sm" style={{ marginTop: 6 }} onClick={reload}>{t("ui.try_again")}</button>
          </div>
        ) : (
          <>
            <div style={{ display: "grid", gridTemplateColumns: phone ? "repeat(3, minmax(0,1fr))" : "repeat(6, minmax(0,1fr))", gap: 10 }}>
              {["steal", "on_track", "bust", "undrafted"].map((k) => (
                <SummaryCard key={k} k={k} phone={phone} n={data?.counts?.[k]} on={verdict === k}
                  onPick={() => { setVerdict(verdict === k ? null : k); setSignal(null); }} />
              ))}
              {["sell_high", "buy_low"].map((k) => (
                <SummaryCard key={k} k={k} phone={phone} n={data?.signals?.[k]} on={signal === k}
                  onPick={() => { setSignal(signal === k ? null : k); setVerdict(null); }} />
              ))}
            </div>

            <div className="fz-sticky">
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: phone ? "nowrap" : "wrap", overflowX: phone ? "auto" : "visible" }}>
                <label className={`fz-search${q ? " filled" : ""}`} style={phone ? { minWidth: 150 } : undefined}>
                  <PaIcon name="search" size={16} style={{ color: "var(--text-muted)" }} />
                  <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("fz.rk.search")} aria-label={t("fz.rk.search")} />
                </label>
                <div style={{ display: "flex", gap: 2 }}>
                  {POS.map((k) => <button key={k} className={`fz-chipbtn${pos === k ? " on" : ""}`} onClick={() => setPos(k)}>{k}</button>)}
                </div>
                <div className="fz-seg sm" role="group" aria-label={t("fz.adp.order")}>
                  {SORTS.map(([l, v]) => (
                    <button key={l} className={(sort?.key ?? null) === (v?.key ?? null) && (sort?.dir ?? null) === (v?.dir ?? null) ? "on" : ""}
                      onClick={() => setSort(v)}>{t(l)}</button>
                  ))}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <div className="fz-seg sm" role="group" aria-label={t("fz.adp.basis")}>
                    {[["total", t("fz.adp.totals")], ["per_game", t("fz.adp.per_game")]].map(([k, l]) => (
                      <button key={k} aria-pressed={basis === k} className={basis === k ? "on" : ""} onClick={() => setBasis(k)}>{l}</button>
                    ))}
                  </div>
                  <InfoTip label={t("fz.adp.tip_label")} title={t("fz.adp.tip_title")}>
                    <p><b>{t("fz.adp.tip1_name")}</b> {t("fz.adp.tip1_a")} <b>{t("fz.adp.tip1_b2")}</b> {t("fz.adp.tip1_c", { n: data?.min_gp ?? 5 })}</p>
                    <p>{t("fz.adp.tip2_a")} <b>{t("fz.adp.tip2_ros")}</b> {t("fz.adp.tip2_b")}</p>
                    <p>{t("fz.adp.tip3")}</p>
                  </InfoTip>
                </div>
              </div>
              {!phone && (
                <div className="fz-thead" style={{ gridTemplateColumns: cols }}>
                  <span>{t("fz.adp.h.player")}</span><span style={{ textAlign: "right" }}>{t("fz.adp.h.adp")}</span><span style={{ textAlign: "right" }}>{t("fz.adp.h.now")}</span>
                  <span style={{ textAlign: "right" }}>{t("fz.adp.h.diff")}</span><span style={{ textAlign: "right" }}>{t("fz.adp.h.ros")}</span>
                  <span style={{ textAlign: "right" }}>{t("fz.adp.h.gp")}</span><span style={{ textAlign: "right" }}>{t("fz.adp.h.mpg")}</span><span style={{ paddingLeft: 10 }}>{t("fz.adp.h.verdict")}</span>
                </div>
              )}
            </div>

            <div style={{ display: "flex", flexDirection: "column" }}>
              {error && !data && <ErrorNote error={error} onRetry={reload} what={t("fz.adp.what")} />}
              {loading && !fresh && <SkeletonList rows={10} />}
              <div style={{ opacity: loading && data ? 0.55 : 1, transition: "opacity .15s" }}>
                {players.map((p) => (phone ? phoneRow(p) : deskRow(p)))}
              </div>
              {fresh && !loading && players.length === 0 && (
                <div className="fz-state">
                  <span className="t">{t("fz.adp.none")}</span>
                  <button className="fz-btn sm" style={{ marginTop: 6 }} onClick={() => { setVerdict(null); setSignal(null); setPos("All"); setQ(""); }}>{t("fz.adp.clear")}</button>
                </div>
              )}
              {data && data.matched > players.length && (
                <button className="fz-btn" style={{ marginTop: 14, alignSelf: "center" }} onClick={() => setLim({ k: filterKey, n: limit + PAGE })}>
                  {t("fz.adp.more", { n: data.matched - players.length })}
                </button>
              )}
            </div>
            {data && (
              <span className="fz-meta" style={{ lineHeight: 1.6 }}>
                {t("fz.adp.foot", { m: data.matched, total: data.total_players })}
                {" "}{t("fz.adp.foot2", { n: data.undrafted_cut })}
              </span>
            )}
          </>
        )}
      </div>
    </>
  );
}
