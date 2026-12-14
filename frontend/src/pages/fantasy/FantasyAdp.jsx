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
const VERDICTS = {
  steal:        { l: "Steals",        one: "Steal",        c: GOOD,      d: "Ranking well ahead of where they were drafted." },
  on_track:     { l: "On track",      one: "On track",     c: "#8a8a8a", d: "Returning roughly what their draft cost." },
  bust:         { l: "Busts",         one: "Bust",         c: BAD,       d: "Ranking well behind their draft cost, or not playing." },
  undrafted:    { l: "Waiver gems",   one: "Waiver gem",   c: "#FFB11B", d: "Went undrafted in a standard league but rank inside the top 150." },
  small_sample: { l: "Small sample",  one: "Small sample", c: "#8a8a8a", d: "Too few games to rank per game yet." },
};
const SIGNALS = {
  sell_high: { l: "Sell high", c: "#FFB11B", d: "Playing above our rest-of-season projection: the market may pay for the hot start." },
  buy_low:   { l: "Buy low",   c: "#60a5fa", d: "Playing below our rest-of-season projection: we expect a bounce-back." },
};
const SORTS = [["Draft order", null], ["Biggest steals", { key: "edge", dir: "desc" }], ["Biggest busts", { key: "edge", dir: "asc" }],
  ["Current rank", { key: "std_rank", dir: "asc" }], ["Rest of season", { key: "ros_rank", dir: "asc" }]];
const fmtDay = (iso) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "");
const rk = (v) => (v == null ? "–" : Math.round(v));

function diffText(p) {
  if (p.adp == null || p.std_rank == null) return { t: p.gp === 0 ? "No games" : "–", c: p.gp === 0 ? BAD : "#8a8a8a" };
  const d = Math.round(p.adp - p.std_rank);
  return { t: d > 0 ? `+${d}` : d < 0 ? `−${-d}` : "±0", c: (VERDICTS[p.verdict] || {}).c || "#8a8a8a" };
}

function VerdictChip({ p }) {
  const v = VERDICTS[p.verdict];
  const s = SIGNALS[p.signal];
  return (
    <span style={{ display: "inline-flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
      {v && <span className="fz-flag" style={{ color: v.c }}>{v.one}</span>}
      {s && <span className="fz-flag" style={{ color: s.c }} title={s.d}>{s.l}</span>}
      {p.cause === "availability" && <span className="fz-flag" title="Most of the gap comes from missed games, not production">Missed games</span>}
      {p.status && <span className="fz-flag bad" title="Yahoo status at the ADP snapshot">{p.status}</span>}
    </span>
  );
}

function SummaryCard({ k, n, on, onPick, phone }) {
  const v = VERDICTS[k] || SIGNALS[k];
  return (
    <button className="fz-card" onClick={onPick} aria-pressed={on}
      style={{ padding: phone ? "10px 12px" : "14px 16px", display: "flex", flexDirection: "column", gap: 4, textAlign: "left", cursor: "pointer",
        outline: on ? `1px solid ${v.c}` : "none", background: on ? "#141414" : undefined }}>
      <span className="fz-meta" style={{ color: v.c }}>{v.l}</span>
      <span className="fz-num" style={{ fontSize: 26 }}>{n ?? "–"}</span>
      {!phone && <span className="fz-sub" style={{ fontSize: 12, lineHeight: 1.4 }}>{v.d}</span>}
    </button>
  );
}

export default function FantasyAdp() {
  const f = useFantasy();
  const { t } = useLang();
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
    const d = diffText(p);
    return (
      <div key={`${p.player_id}-${p.name}`} className="fz-tr" style={{ gridTemplateColumns: cols }} onClick={() => openPlayer(p)} role="link" tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && openPlayer(p)}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
          <span className="fz-pname">{p.name}</span><PlayerMeta p={p} />
        </div>
        <span className="fz-num fz-muted" style={{ fontSize: 15, textAlign: "right" }} title={p.adp_reliable === false ? `Drafted in ${p.pct_drafted}% of leagues: thin sample` : undefined}>
          {p.adp == null ? "–" : fmt1(p.adp)}{p.adp_reliable === false ? "*" : ""}</span>
        <span className="fz-num" style={{ fontSize: 17, textAlign: "right" }}>{rk(p.std_rank)}</span>
        <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: d.c }}>{d.t}</span>
        <span className="fz-num fz-muted" style={{ fontSize: 15, textAlign: "right" }}>{rk(p.ros_rank)}</span>
        <span className="fz-num" style={{ fontSize: 14, textAlign: "right" }} title={p.team_gp ? `${p.gp} of ${p.team_gp} team games` : undefined}>
          {p.gp}<span className="fz-muted">/{p.team_gp ?? "–"}</span></span>
        <span className="fz-num" style={{ fontSize: 14, textAlign: "right" }}>{p.mpg == null ? "–" : fmt1(p.mpg)}</span>
        <span style={{ paddingLeft: 10 }}><VerdictChip p={p} /></span>
      </div>
    );
  };

  const phoneRow = (p) => {
    const d = diffText(p);
    return (
      <div key={`${p.player_id}-${p.name}`} className="fz-row" style={{ display: "flex", flexDirection: "column", gap: 8, padding: "12px 0", cursor: "pointer" }} onClick={() => openPlayer(p)}>
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) auto", gap: 10, alignItems: "center" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
            <span className="fz-pname" style={{ fontSize: 15 }}>{p.name}</span><PlayerMeta p={p} />
          </div>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
            <span className="fz-num" style={{ fontSize: 20, lineHeight: 1, color: d.c }}>{d.t}</span>
            <span style={{ fontSize: 12 }} className="fz-muted">ADP {p.adp == null ? "–" : Math.round(p.adp)} → now {rk(p.std_rank)}</span>
          </div>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
          <VerdictChip p={p} />
          <span className="fz-meta">{p.gp} GP · ROS {rk(p.ros_rank)}</span>
        </div>
      </div>
    );
  };

  const asOf = data?.as_of;
  const sub = data
    ? `Through ${fmtDay(asOf)} · ${Math.round(data.team_games)} team games · ADP snapshot ${fmtDay(data.adp_snapshot)}`
    : "Preseason draft cost against what players have actually returned this season";

  return (
    <>
      <SEO title="Fantasy ADP vs actual" description="Preseason Yahoo ADP compared with season-to-date fantasy ranks: steals, busts, waiver gems, buy-low and sell-high." path="/basketball/fantasy/adp" />
      <div className="fz-page" style={{ gap: 18 }}>
        <div className="fz-head">
          <div className="fz-head-l">
            <p className="pa-eyebrow">Fantasy · ADP vs actual</p>
            <h1 className="fz-h1">ADP vs actual</h1>
            <span className="fz-sub">{sub}</span>
            {f.isCustom && <span className="fz-meta">Custom league: ranked with the closest Yahoo preset ({preset.replace("yahoo_", "").replace(/_/g, " ")}).</span>}
          </div>
          <div className={`fz-seg${phone ? " scroll" : ""}`}>
            {FORMATS.map((o) => (
              <button key={o.k} className={!f.isCustom && f.f === o.k ? "on" : ""} onClick={() => f.set({ f: o.k })}>{t(`fz.fmt.${o.k}.short`)}</button>
            ))}
          </div>
        </div>

        {notStarted ? (
          <div className="fz-state">
            <span className="t">Season-to-date data is not ready yet</span>
            <span className="b">It refreshes hourly once games are played. Check back shortly.</span>
            <button className="fz-btn sm" style={{ marginTop: 6 }} onClick={reload}>Try again</button>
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
                  <PaIcon name="search" size={16} color="#8a8a8a" />
                  <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search players" aria-label="Search players" />
                </label>
                <div style={{ display: "flex", gap: 2 }}>
                  {POS.map((k) => <button key={k} className={`fz-chipbtn${pos === k ? " on" : ""}`} onClick={() => setPos(k)}>{k}</button>)}
                </div>
                <div className="fz-seg sm" role="group" aria-label="Order">
                  {SORTS.map(([l, v]) => (
                    <button key={l} className={(sort?.key ?? null) === (v?.key ?? null) && (sort?.dir ?? null) === (v?.dir ?? null) ? "on" : ""}
                      onClick={() => setSort(v)}>{l}</button>
                  ))}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <div className="fz-seg sm" role="group" aria-label="Rank basis">
                    {[["total", "Totals"], ["per_game", "Per game"]].map(([k, l]) => (
                      <button key={k} aria-pressed={basis === k} className={basis === k ? "on" : ""} onClick={() => setBasis(k)}>{l}</button>
                    ))}
                  </div>
                  <InfoTip label="How the current rank is computed" title="Current rank">
                    <p><b>Totals</b> counts games played: a star who missed half the season ranks lower. <b>Per game</b> ranks production only, for players with at least {data?.min_gp ?? 5} games.</p>
                    <p>Both use only games played so far, valued with the same engine as our rankings. <b>ROS</b> is our updated rest-of-season projection: the preseason prior blended with those games.</p>
                    <p>A verdict needs a clear gap relative to draft cost: going from pick 3 to 6 counts about as much as 120 to 160. An asterisk on ADP means fewer than half of Yahoo leagues drafted the player.</p>
                  </InfoTip>
                </div>
              </div>
              {!phone && (
                <div className="fz-thead" style={{ gridTemplateColumns: cols }}>
                  <span>Player</span><span style={{ textAlign: "right" }}>ADP</span><span style={{ textAlign: "right" }}>Now</span>
                  <span style={{ textAlign: "right" }}>Diff</span><span style={{ textAlign: "right" }}>ROS</span>
                  <span style={{ textAlign: "right" }}>GP</span><span style={{ textAlign: "right" }}>MPG</span><span style={{ paddingLeft: 10 }}>Verdict</span>
                </div>
              )}
            </div>

            <div style={{ display: "flex", flexDirection: "column" }}>
              {error && !data && <ErrorNote error={error} onRetry={reload} what="the ADP comparison" />}
              {loading && !fresh && <SkeletonList rows={10} />}
              <div style={{ opacity: loading && data ? 0.55 : 1, transition: "opacity .15s" }}>
                {players.map((p) => (phone ? phoneRow(p) : deskRow(p)))}
              </div>
              {fresh && !loading && players.length === 0 && (
                <div className="fz-state">
                  <span className="t">No players match</span>
                  <button className="fz-btn sm" style={{ marginTop: 6 }} onClick={() => { setVerdict(null); setSignal(null); setPos("All"); setQ(""); }}>Clear filters</button>
                </div>
              )}
              {data && data.matched > players.length && (
                <button className="fz-btn" style={{ marginTop: 14, alignSelf: "center" }} onClick={() => setLim({ k: filterKey, n: limit + PAGE })}>
                  Show more ({data.matched - players.length} left)
                </button>
              )}
            </div>
            {data && (
              <span className="fz-meta" style={{ lineHeight: 1.6 }}>
                {data.matched} of {data.total_players} players · Diff = ADP − current rank (positive = returning more than the draft cost) ·
                {" "}Waiver gems: no ADP inside a {data.undrafted_cut}-pick draft.
              </span>
            )}
          </>
        )}
      </div>
    </>
  );
}
