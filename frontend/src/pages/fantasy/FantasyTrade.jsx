// Tasarım 12 — takas analizi. İki tarafa da oyuncu dokun; sonuç canlı yeniden hesaplanır.
// Sunucu (Faz 4): takas öncesi / sonrası kadroyla AYNI sezonlar oynatılır (ortak rastgele sayılar), fark verilir.
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import RosterSourceBar from "./RosterSourceBar";
import { BAD, ErrorNote, GOOD, SkeletonList, TeamSimLabel, ValidationNotice, WarmupNote, fmt1, ordinal, pct } from "./ui";
import { useFantasy, useIsPhone } from "./useFantasy";
import { useRosterSource } from "./useRosterSource";

const SIMS = 250;
const SEED = 7;
const LEAGUE_SEED = 1;              // "roster" kaynağında aynı simüle rakip seti (sayfa boyunca sabit)
const EMPTY = { key: null, give: [], get: [], partner: null, extra: {} };

const sgnPct = (v) => `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.abs(Math.round(v * 100))}`;
const tone = (v, eps = 0.005) => (v > eps ? GOOD : v < -eps ? BAD : "#8a8a8a");

const SIG = {
  sell_high: { l: "Sell high", c: "#FFB11B", d: "Ranking well above our rest-of-season projection: sell while the numbers look good." },
  buy_low:   { l: "Buy low",   c: "#60a5fa", d: "Ranking well below our rest-of-season projection: we expect a bounce-back." },
};
const rk = (v) => (v == null ? "–" : `#${v}`);

function SignalChip({ s }) {
  const v = s && SIG[s.signal];
  if (!v) return null;
  return <span className="fz-flag" style={{ color: v.c }} title={`${v.d} Now ${rk(s.std_rank)}, rest of season ${rk(s.ros_rank)}.`}>{v.l}</span>;
}

// Takas önerileri: ADP kıyasındaki sinyallerden (api /trade/ideas). Karar analizörün; kart yalnız seçimi doldurur.
// Paketler: 1×1, 2×1, 1×2, 3×2, 2×3 (verilen × alınan).
const SHAPE_LABEL = { "1x1": "1 for 1", "2x1": "2 for 1", "1x2": "1 for 2", "3x2": "3 for 2", "2x3": "2 for 3" };
const sameSet = (a, b) => a.length === b.length && a.every((x) => b.includes(x));

function Side({ list, tag, color, phone }) {
  return (
    <span style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0 }}>
      <span className="fz-meta" style={{ color, whiteSpace: "nowrap" }}>{tag}</span>
      {list.map((p) => (
        <span key={p.player_id} style={{ display: "flex", flexDirection: "column", minWidth: 0 }}>
          <span style={{ fontSize: 14, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</span>
          <span className="fz-meta" style={{ whiteSpace: "nowrap", fontSize: phone ? 11 : undefined }}>Now {rk(p.std_rank)} · ROS {rk(p.ros_rank)}</span>
        </span>
      ))}
    </span>
  );
}

function Ideas({ data, onPick, active, phone }) {
  const [all, setAll] = useState(false);
  const [shape, setShape] = useState(null);
  const pool = (data.ideas || []).filter((i) => !shape || i.shape === shape);
  const ideas = pool.slice(0, phone && !all ? 3 : undefined);
  const more = pool.length - ideas.length;
  const present = (data.shapes || []).filter((sh) => (data.ideas || []).some((i) => i.shape === sh));
  return (
    <div className="fz-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 10, flexWrap: "wrap" }}>
        <span className="fz-h2">Trade ideas</span>
        <span className="fz-meta">Season to date through {new Date(`${data.as_of}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" })}</span>
      </div>
      <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.5 }}>
        Rival managers judge players by how they rank now; we look at the rest of the season. Each idea gives up players whose current
        value looks at least as good as what you get back, while our projection says you come out ahead for the rest of the year.
        Packages add up value over replacement, so two average players do not equal one star. Tap one to run it through the analyzer.
      </span>
      {present.length > 1 && (
        <div className="fz-seg sm" role="group" aria-label="Trade size" style={{ alignSelf: "flex-start", flexWrap: "wrap" }}>
          <button className={!shape ? "on" : ""} onClick={() => { setShape(null); setAll(false); }}>All</button>
          {present.map((sh) => <button key={sh} className={shape === sh ? "on" : ""} onClick={() => { setShape(sh); setAll(false); }}>{SHAPE_LABEL[sh] || sh}</button>)}
        </div>
      )}
      {pool.length === 0 ? (
        <span className="fz-sub" style={{ fontSize: 13 }}>
          {data.buy_low?.length
            ? "No trade fits right now: your players already project better than the buy-low targets around the league."
            : "No buy-low targets on rival rosters right now."}
        </span>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr" : "repeat(2, minmax(0,1fr))", gap: 8 }}>
          {ideas.map((i) => {
            const on = active(i);
            return (
              <button key={`${i.give.join("-")}_${i.get.join("-")}`} className="fz-row" onClick={() => onPick(i)} aria-pressed={on}
                style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 14px minmax(0,1fr)", gap: phone ? 6 : 10, alignItems: "center", textAlign: "left",
                         padding: "10px 12px", borderRadius: 8, border: 0, color: "inherit", cursor: "pointer",
                         background: on ? "rgba(255,177,27,.09)" : "#101010", boxShadow: on ? "inset 0 0 0 1px rgba(255,177,27,.55)" : undefined }}>
                <Side phone={phone} list={i.give_info} tag={`${SHAPE_LABEL[i.shape] || i.shape} · ${i.kind === "sell_high" ? "Sell high" : "You give"}`} color={i.kind === "sell_high" ? SIG.sell_high.c : "#8a8a8a"} />
                <span className="fz-muted" aria-hidden>→</span>
                <Side phone={phone} list={i.get_info} tag={`Team ${i.partner} · ${i.get_info.some((p) => p.signal === "buy_low") ? "Buy low" : "You get"}`} color={SIG.buy_low.c} />
              </button>
            );
          })}
        </div>
      )}
      {more > 0 && <button className="fz-btn sm" style={{ alignSelf: "flex-start" }} onClick={() => setAll(true)}>Show {more} more</button>}
    </div>
  );
}

function PlayerRow({ p, on, onClick, right, sig }) {
  return (
    <button className="fz-row" onClick={onClick} aria-pressed={on}
      style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) auto", gap: 10, alignItems: "center", minHeight: 48, width: "100%", textAlign: "left",
               background: on ? "rgba(255,177,27,.09)" : "transparent", border: 0, borderRadius: 8, padding: "0 10px", cursor: "pointer",
               boxShadow: on ? "inset 0 0 0 1px rgba(255,177,27,.55)" : undefined, color: "inherit" }}>
      <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
        <span style={{ fontSize: 14, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</span>
        <span className="fz-meta" style={{ display: "flex", gap: 8, alignItems: "center" }}>{p.team} · {p.eligible.join(",") || "Util"}<SignalChip s={sig} /></span>
      </span>
      <span className="fz-num" style={{ fontSize: 16 }}>{right ?? fmt1(p.value)}</span>
    </button>
  );
}

function Delta({ label, now, after, fmt, dfmt, higherBetter = true, eps }) {
  const d = higherBetter ? after - now : now - after;       // + = senin lehine (sıralamada kazanılan basamak dahil)
  const flat = Math.abs(d) < eps;
  return (
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 10 }}>
      <span className="fz-muted" style={{ fontSize: 13 }}>{label}</span>
      <span style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
        <span className="fz-meta">from {fmt(now)}</span>
        <span className="fz-num" style={{ fontSize: 20 }}>{fmt(after)}</span>
        <span className="fz-num" style={{ fontSize: 14, color: flat ? "#8a8a8a" : d > 0 ? GOOD : BAD, minWidth: 44, textAlign: "right" }}>
          {flat ? "±0" : `${d > 0 ? "+" : "−"}${dfmt(Math.abs(d))}`}
        </span>
      </span>
    </div>
  );
}

function Result({ r, f, onRetry }) {
  const cats = r.categories || [];
  const good = r.verdict === "Good for you";
  const bad = r.verdict === "Bad for you";
  return (
    <div className="fz-card" style={{ padding: "22px 24px", display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <span className="fz-d" style={{ fontSize: 30, lineHeight: 1.1, color: good ? GOOD : bad ? BAD : "#e5e5e5" }}>{r.verdict}</span>
        <span className="fz-sub" style={{ lineHeight: 1.5 }}>{r.why}</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {cats.length > 0
          ? <Delta label="Cats / week" now={r.before.category_wins_per_week} after={r.after.category_wins_per_week} fmt={(v) => v.toFixed(1)} dfmt={(d) => d.toFixed(1)} eps={0.05} />
          : <Delta label="Matchup win rate" now={r.before.all_play_rate} after={r.after.all_play_rate} fmt={(v) => pct(v)} dfmt={(d) => `${(d * 100).toFixed(1)}`} eps={0.004} />}
        <Delta label="Standing" now={r.before.rank_mean} after={r.after.rank_mean} fmt={(v) => ordinal(Math.round(v))} dfmt={(d) => d.toFixed(1)} higherBetter={false} eps={0.1} />
        <Delta label="Playoff odds" now={r.before.playoff_prob} after={r.after.playoff_prob} fmt={(v) => pct(v)} dfmt={(d) => `${Math.round(d * 100)}`} eps={0.01} />
        <span className="fz-meta">
          {r.scope?.mode === "rest" ? `Rest of season, from week ${r.scope.from_week}: only games still to play count. ` : ""}
          Average finish is over {r.sims} simulated seasons; the verdict rests on weekly matchup win rate, the steadiest of these.
        </span>
        <TeamSimLabel engine={r.engine} onRetry={onRetry} />
      </div>
      {cats.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <div style={{ display: "grid", gridTemplateColumns: "48px 1fr 56px 56px", gap: 10, fontSize: 12, color: "#8a8a8a", paddingBottom: 4 }}>
            <span /><span>Chance to win the category, per week</span><span style={{ textAlign: "right" }}>Now</span><span style={{ textAlign: "right" }}>After</span>
          </div>
          {cats.map((c) => (
            <div key={c.cat} style={{ display: "grid", gridTemplateColumns: "48px 1fr 56px 56px", gap: 10, alignItems: "center", minHeight: 30 }}>
              <span className="fz-num" style={{ fontSize: 14, color: "#8a8a8a" }}>{c.cat}</span>
              <span className="fz-num" style={{ fontSize: 14, color: tone(c.change, 0.01) }}>{Math.abs(c.change) < 0.01 ? "±0" : sgnPct(c.change)}</span>
              <span className="fz-num" style={{ fontSize: 14, textAlign: "right", color: "#8a8a8a" }}>{Math.round(c.now * 100)}%</span>
              <span className="fz-num" style={{ fontSize: 15, textAlign: "right" }}>{Math.round(c.after * 100)}%</span>
            </div>
          ))}
        </div>
      )}
      {r.roster_notes.length > 0 && (
        <div className="fz-notice" style={{ alignItems: "flex-start" }}>
          <span className="dot" style={{ marginTop: 6, flexShrink: 0 }} />
          <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>{r.roster_notes.map((n) => <span key={n}>{n}</span>)}</span>
        </div>
      )}
      <ValidationNotice v={r.validation} />
      <span className="fz-meta">{f.isCustom ? "Custom league" : f.fmtInfo.label} · {r.sims} simulated seasons, both rosters played through the same seasons.</span>
    </div>
  );
}

export default function FantasyTrade() {
  const f = useFantasy();
  const phone = useIsPhone();
  const navigate = useNavigate();
  const { isLoggedIn } = useAuth();
  const rs = useRosterSource(f, isLoggedIn);
  const { body, ctxKey } = rs;
  const [league, setLeague] = useState({ key: null, data: null, error: null });
  const [selRaw, setSelRaw] = useState(EMPTY);
  const [resRaw, setResRaw] = useState({ key: null, data: null, error: null, loading: false });
  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  const seq = useRef(0);
  const [ideas, setIdeas] = useState({ key: null, data: null });
  const [tryN, setTryN] = useState(0);

  const sel = selRaw.key === ctxKey ? selRaw : { ...EMPTY, key: ctxKey };
  const update = (patch) => setSelRaw({ ...sel, ...patch });

  useEffect(() => {
    if (!body) return undefined;
    let live = true;
    fz.leagueRosters({ ...body, league_seed: LEAGUE_SEED })
      .then((data) => { if (live) setLeague({ key: ctxKey, data, error: null }); })
      .catch((error) => { if (live) setLeague({ key: ctxKey, data: null, error }); });
    return () => { live = false; };
  }, [ctxKey]);   // eslint-disable-line react-hooks/exhaustive-deps

  // Öneriler: sezon içi veri yoksa (503) ya da hata olursa panel görünmez; analizör etkilenmez.
  useEffect(() => {
    if (!body) return undefined;
    let live = true;
    fz.tradeIdeas({ ...body, league_seed: LEAGUE_SEED })
      .then((data) => { if (live) setIdeas({ key: ctxKey, data }); })
      .catch(() => { if (live) setIdeas({ key: ctxKey, data: null }); });
    return () => { live = false; };
  }, [ctxKey]);   // eslint-disable-line react-hooks/exhaustive-deps
  const idea = ideas.key === ctxKey ? ideas.data : null;
  const sigOf = (id) => idea?.signals?.[String(id)];

  const lg = league.key === ctxKey ? league : { data: null, error: null };
  const slot = body?.slot;
  const rosters = lg.data?.rosters || {};
  const mine = rosters[String(slot)] || [];
  const others = Object.keys(rosters).map(Number).filter((t) => t !== slot).sort((a, b) => a - b);
  const partner = sel.partner ?? others[0] ?? null;
  const theirs = partner ? rosters[String(partner)] || [] : [];
  const byId = Object.fromEntries(Object.values(rosters).flat().map((p) => [p.player_id, p]));
  const lookup = (id) => byId[id] || sel.extra[id];
  const extras = sel.get.filter((id) => !theirs.some((p) => p.player_id === id));    // aramayla eklenenler

  const toggle = (key, id) => update({ [key]: sel[key].includes(id) ? sel[key].filter((x) => x !== id) : [...sel[key], id].slice(0, 5) });

  // Arama: kadrolarda olmayan oyuncuları da "get" tarafına ekleyebil
  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) return undefined;
    const t = setTimeout(() => {
      fz.rankings(f.apiFormat, f.apiTeams, { search: term, limit: 6 }).then((d) => setHits(d.players || [])).catch(() => setHits([]));
    }, 250);
    return () => clearTimeout(t);
  }, [q, f.apiFormat, f.apiTeams]);
  const shownHits = q.trim().length < 2 ? [] : hits;
  const addExtra = (p) => {
    const info = { player_id: p.player_id, name: p.name, team: p.team, eligible: p.eligible, value: p.value };
    update({ get: sel.get.includes(p.player_id) ? sel.get : [...sel.get, p.player_id].slice(0, 5), extra: { ...sel.extra, [p.player_id]: info } });
    setQ("");
  };

  // Canlı analiz: seçim değişince kısa beklemeyle
  const anaKey = sel.give.length && sel.get.length ? JSON.stringify([ctxKey, sel.give, sel.get]) : null;
  useEffect(() => {
    if (!anaKey || !body) return undefined;
    const my = ++seq.current;
    const t = setTimeout(async () => {
      setResRaw((r) => ({ ...r, loading: true }));
      try {
        const data = await fz.trade({ ...body, league_seed: LEAGUE_SEED, give: sel.give, get: sel.get, sims: SIMS, seed: SEED });
        if (my === seq.current) setResRaw({ key: anaKey, data, error: null, loading: false });
      } catch (error) {
        if (my === seq.current) setResRaw({ key: anaKey, data: null, error, loading: false });
      }
    }, 350);
    return () => clearTimeout(t);
  }, [anaKey, tryN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const res = resRaw.key === anaKey ? resRaw : { data: null, error: null };
  const stale = anaKey && (resRaw.loading || resRaw.key !== anaKey);

  const sideStyle = { display: "flex", flexDirection: "column", gap: 4, minWidth: 0 };
  return (
    <>
      <SEO title="Fantasy trade analyzer" description="See how a trade changes your playoff odds, weekly matchups and category strengths." path="/basketball/fantasy/trade" />
      <div className="fz-page" style={{ gap: 22, maxWidth: 1300 }}>
        <div className="fz-head"><div className="fz-head-l">
          <p className="pa-eyebrow">Fantasy · Trade</p>
        <h1 className="fz-h1">Trade analyzer</h1>
          <span className="fz-sub">Tap players on either roster to build the trade. Results recompute live.</span>
        </div></div>
        <RosterSourceBar rs={rs} />
        {rs.error && <ErrorNote error={rs.error} what="the saved draft" />}

        {!body && (
          <div className="fz-card" style={{ padding: "26px 24px", display: "flex", flexDirection: "column", gap: 12, alignItems: "flex-start" }}>
            <span className="fz-h2">No roster to trade with yet</span>
            <span className="fz-sub" style={{ maxWidth: 560, lineHeight: 1.55 }}>Finish a mock draft, fill your roster in the assistant, or pick a saved draft. The analyzer plays your roster and the trade partner's through the season.</span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="fz-btn light" onClick={() => navigate(`/basketball/fantasy/mock${f.query}`)}>Start a mock draft</button>
              <button className="fz-btn" onClick={() => navigate(`/basketball/fantasy/assistant${f.query}`)}>Open the assistant</button>
            </div>
          </div>
        )}
        {body && !lg.data && !lg.error && <SkeletonList rows={6} height={44} />}
        {lg.error && <ErrorNote error={lg.error} what="the rosters" />}

        {lg.data && (
          <>
            {idea && (
              <Ideas data={idea} phone={phone}
                active={(i) => sameSet(sel.give, i.give) && sameSet(sel.get, i.get)}
                onPick={(i) => update({ give: i.give, get: i.get, partner: i.partner })} />
            )}
            <div style={{ display: "grid", gridTemplateColumns: phone ? "1fr" : "minmax(0,1fr) minmax(0,1fr)", gap: phone ? 22 : 28 }}>
              <div style={sideStyle}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingBottom: 4 }}>
                  <span className="fz-h2">You give</span><span className="fz-meta">Your roster · value</span>
                </div>
                {mine.map((p) => <PlayerRow key={p.player_id} p={p} sig={sigOf(p.player_id)} on={sel.give.includes(p.player_id)} onClick={() => toggle("give", p.player_id)} />)}
              </div>
              <div style={sideStyle}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, paddingBottom: 4 }}>
                  <span className="fz-h2">You get</span>
                  <select className="fz-btn sm" value={partner ?? ""} aria-label="Trade partner" onChange={(e) => update({ partner: Number(e.target.value), get: [] })}>
                    {others.map((t) => <option key={t} value={t}>Team {t}</option>)}
                  </select>
                </div>
                {theirs.map((p) => <PlayerRow key={p.player_id} p={p} sig={sigOf(p.player_id)} on={sel.get.includes(p.player_id)} onClick={() => toggle("get", p.player_id)} />)}
                {extras.map((id) => (
                  <PlayerRow key={id} p={lookup(id)} on right="×" onClick={() => toggle("get", id)} />
                ))}
                <div style={{ display: "flex", flexDirection: "column", gap: 4, paddingTop: 8 }}>
                  <input className="fz-input" placeholder="Or search any player…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search any player to receive" />
                  {shownHits.map((p) => (
                    <button key={p.player_id} className="fz-row" onClick={() => addExtra(p)}
                      style={{ display: "flex", justifyContent: "space-between", minHeight: 40, alignItems: "center", background: "none", border: 0, color: "inherit", cursor: "pointer", padding: "0 10px" }}>
                      <span style={{ fontSize: 14 }}>{p.name} <span className="fz-meta">{p.team}</span></span><span className="fz-meta">Add</span>
                    </button>
                  ))}
                </div>
                {lg.data.mode === "simulated_rivals" && (
                  <span className="fz-meta" style={{ lineHeight: 1.5, paddingTop: 6 }}>Rival rosters here are simulated from how bots draft. Search adds any real player, even from a team not listed.</span>
                )}
              </div>
            </div>

            {!(sel.give.length && sel.get.length) && (
              <span className="fz-sub">Pick players on both sides to see how the trade changes your team.</span>
            )}
            {res.error && <ErrorNote error={res.error} what="the trade analysis" />}
            {res.data && (
              <div style={{ opacity: stale ? 0.5 : 1, transition: "opacity .15s" }}>
                <Result r={res.data} f={f} onRetry={() => { setResRaw({ key: null, data: null, error: null, loading: true }); setTryN((n) => n + 1); }} />
              </div>
            )}
            {stale && !res.data && <SkeletonList rows={4} height={40} />}
            <WarmupNote active={!!stale} />
          </>
        )}
      </div>
    </>
  );
}
