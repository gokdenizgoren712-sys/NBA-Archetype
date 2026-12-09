import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import useMediaQuery from "../../hooks/useMediaQuery";
import { useAuth } from "../../contexts/AuthContext";
import PlayerCard from "../../components/PlayerCard";
import { shareText } from "../../lib/arcade";
import { LISTS, STARTERS, canPlace, clearSlot, emptyPayload, filled, filterPool, firstEmpty, listReq, locate, placeAt, shareUrl } from "../../lib/predictions";
import "./arcade.css";

const BASE = "/basketball/game/predictions";
const KIND_TABS = [["mvp", "MVP"], ["all-star", "All-Star"], ["all-nba", "All-NBA"]];
const POS = ["PG", "SG", "SF", "PF", "C"];
const useFine = () => useMediaQuery("(min-width: 900px) and (hover: hover) and (pointer: fine)");

function KindTabs({ kind, to }) {
  const nav = useNavigate();
  return (
    <div className="ax-tabs" role="group" aria-label="List type">
      {KIND_TABS.map(([k, l]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => nav(to(k))}>{l}</button>)}
    </div>
  );
}

function Overlap({ o }) {
  if (!o) return null;
  return (
    <p className="pl-overlap" role="status">
      <strong>{o.pct}%</strong> overlap with Primary Arch — {o.common} of {o.total} players in common, {o.exact} in the exact same spot.
    </p>
  );
}

/** Bir slot: dolu → kart (masaüstünde sürüklenebilir), boş → "+". Tıkla/Enter → seçici. */
function Slot({ n, label, info, fine, onOpen, onDropName, onClear }) {
  const [over, setOver] = useState(false);
  const aria = info ? `${label} ${n}: ${info.name}. Press Enter to change.` : `${label} ${n}: empty. Press Enter to choose a player.`;
  return (
    <div className={`pl-slot${over ? " over" : ""}${info ? " full" : ""}`}
      onDragOver={fine ? (e) => { e.preventDefault(); setOver(true); } : undefined}
      onDragLeave={fine ? () => setOver(false) : undefined}
      onDrop={fine ? (e) => { e.preventDefault(); setOver(false); const nm = e.dataTransfer.getData("text/plain"); if (nm) onDropName(nm); } : undefined}>
      <span className="pl-n" aria-hidden="true">{n}</span>
      <button type="button" className="pl-slotbtn" aria-label={aria} onClick={onOpen}
        draggable={fine && !!info} onDragStart={fine && info ? (e) => { e.dataTransfer.setData("text/plain", info.name); e.dataTransfer.effectAllowed = "move"; } : undefined}>
        {info ? <PlayerCard size="xs" interactive={false} player={info.card} /> : <span className="pl-plus">+</span>}
      </button>
      {info && <button type="button" className="pl-x" aria-label={`Remove ${info.name}`} onClick={onClear}>×</button>}
    </div>
  );
}

function Picker({ title, players, taken, onPick, onClose, onClear, canClear }) {
  const [f, setF] = useState({ q: "", pos: "", arch: "", team: "" });
  const ref = useRef(null);
  useEffect(() => { ref.current?.focus(); const k = (e) => e.key === "Escape" && onClose(); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, [onClose]);
  const rows = useMemo(() => filterPool(players, f).slice(0, 80), [players, f]);
  return (
    <div className="pl-sheetbg" onClick={onClose}>
      <div className="pl-sheet" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="pl-sheethead"><strong>{title}</strong><button type="button" className="ax-btn ghost" onClick={onClose}>Close</button></div>
        <input ref={ref} className="pl-input" type="search" placeholder="Search players…" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} aria-label="Search players" />
        <Filters players={players} f={f} setF={setF} />
        <ul className="pl-rows">
          {rows.map((p) => (
            <li key={p.name}>
              <button type="button" disabled={false} onClick={() => onPick(p)}>
                <strong>{p.name}</strong><span className="ax-note">{p.team} · {p.pos} · {p.arch}</span>
                {taken.has(p.name) && <em className="ax-note">in list — will move</em>}
              </button>
            </li>
          ))}
          {!rows.length && <li className="ax-note">No players match.</li>}
        </ul>
        {canClear && <button type="button" className="ax-btn ghost" onClick={onClear}>Clear this slot</button>}
      </div>
    </div>
  );
}

function Filters({ players, f, setF }) {
  const teams = useMemo(() => [...new Set(players.map((p) => p.team))].sort(), [players]);
  const archs = useMemo(() => [...new Set(players.map((p) => p.arch))].sort(), [players]);
  const sel = (key, label, opts) => (
    <select aria-label={label} value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}>
      <option value="">{label}</option>{opts.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
  return <div className="pl-filters">{sel("pos", "Position", POS)}{sel("arch", "Archetype", archs)}{sel("team", "Team", teams)}</div>;
}

export default function PredictionLists() {
  const { kind: k } = useParams();
  const kind = LISTS[k] ? k : "mvp";
  return <Builder key={kind} kind={kind} />;
}

function Builder({ kind }) {
  const { isLoggedIn } = useAuth();
  const fine = useFine();
  const spec = LISTS[kind];
  const [pool, setPool] = useState(null);
  const [payload, setPayload] = useState(() => emptyPayload(kind));
  const [meta, setMeta] = useState({ uid: null, overlap: null, saved: false, msg: null, err: null });
  const [picker, setPicker] = useState(null);   // {group, idx}
  const [pf, setPf] = useState({ q: "", pos: "", arch: "", team: "" });
  const dirty = useRef(false);

  useEffect(() => {
    let off = false;
    listReq("GET", "/pool").then((d) => { if (!off) setPool(d); }).catch((e) => { if (!off) setPool({ players: [], message: e.message }); });
    if (isLoggedIn) {
      listReq("GET", `/mine/${kind}`).then((d) => {
        if (off) return;
        if (d.payload && !dirty.current) setPayload(d.payload);
        setMeta((m) => ({ ...m, uid: d.user_id, overlap: d.overlap || null, saved: !!d.payload }));
      }).catch(() => {});
    }
    return () => { off = true; };
  }, [kind, isLoggedIn]);

  const byName = useMemo(() => Object.fromEntries((pool?.players || []).map((p) => [p.name, p])), [pool]);
  const taken = useMemo(() => new Set(Object.values(payload).flat().filter(Boolean)), [payload]);
  const change = useCallback((fn) => { dirty.current = true; setPayload(fn); setMeta((m) => ({ ...m, saved: false, msg: null, err: null })); }, []);

  const put = (group, idx, name) => {
    const p = byName[name];
    if (!p) return;
    if (!canPlace(kind, group, p)) { setMeta((m) => ({ ...m, err: `${p.name} plays in the ${p.conf}ern Conference — pick a ${p.conf} slot.` })); return; }
    change((cur) => placeAt(cur, group, idx, name));
  };
  const dropToPool = (e) => { e.preventDefault(); const nm = e.dataTransfer.getData("text/plain"); const at = nm && locate(payload, nm); if (at) change((cur) => clearSlot(cur, at[0], at[1])); };
  const quickAdd = (p) => { if (taken.has(p.name)) return; const at = firstEmpty(kind, payload, p); if (at) put(at[0], at[1], p.name); else setMeta((m) => ({ ...m, err: "No empty slot for this player." })); };

  const save = async () => {
    setMeta((m) => ({ ...m, err: null, msg: null }));
    try {
      const r = await listReq("PUT", `/mine/${kind}`, { payload });
      setMeta((m) => ({ ...m, uid: r.user_id, overlap: r.overlap, saved: true, msg: "Saved." }));
    } catch (e) { setMeta((m) => ({ ...m, err: e.message })); }
  };
  const share = async () => { const url = shareUrl(window.location.origin, meta.uid, kind); const r = await shareText(`My ${spec.title} on Primary Arch\n${url}`); setMeta((m) => ({ ...m, msg: r === "copied" ? "Link copied." : m.msg })); };

  const poolRows = useMemo(() => filterPool(pool?.players || [], pf).slice(0, 120), [pool, pf]);
  const info = (g, i) => { const n = payload[g][i]; return n ? (byName[n] || { name: n, card: { PLAYER_NAME: n } }) : null; };
  const cur = picker && payload[picker.group][picker.idx];
  const label = (g) => (kind === "mvp" ? "Rank" : `${spec.groups[g].label} slot`);

  return (
    <div className="ax pl">
      <SEO title={`My ${spec.title} prediction`} description="Build your own MVP, All-Star or All-NBA prediction and compare it with Primary Arch's model." path={`${BASE}/mine/${kind}`} noindex />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow"><Link to={BASE}>Predictions</Link> · my lists</p>
          <h1>{spec.title}</h1>
          <p className="ax-sub">{fine ? "Drag players from the pool into slots, between slots, or back to the pool. " : "Tap a slot to search and pick a player. "}Enter on any slot opens the picker.</p>
        </div>
        <KindTabs kind={kind} to={(k) => `${BASE}/mine/${k}`} />
      </div>
      {pool?.message && <p className="ax-note" role="note">{pool.message}</p>}

      <div className={`pl-layout${fine ? " withpool" : ""}`}>
        <div className="pl-groups">
          {Object.entries(spec.groups).map(([g, v]) => (
            <section key={g} aria-label={v.label}>
              <p className="ax-eyebrow">{v.label}{kind === "all-star" ? " · first 5 are starters" : ""}</p>
              <div className="pl-grid">
                {payload[g].map((_, i) => (
                  <div key={i} className={kind === "all-star" && i === STARTERS ? "pl-break" : undefined}>
                    <Slot n={i + 1} label={label(g)} info={info(g, i)} fine={fine}
                      onOpen={() => setPicker({ group: g, idx: i })} onDropName={(nm) => put(g, i, nm)} onClear={() => change((c) => clearSlot(c, g, i))} />
                  </div>
                ))}
              </div>
            </section>
          ))}
        </div>

        {fine && (
          <aside className="pl-pool" aria-label="Player pool" onDragOver={(e) => e.preventDefault()} onDrop={dropToPool}>
            <input className="pl-input" type="search" placeholder="Search the pool…" aria-label="Search the pool" value={pf.q} onChange={(e) => setPf({ ...pf, q: e.target.value })} />
            <Filters players={pool?.players || []} f={pf} setF={setPf} />
            <div className="pl-poolgrid">
              {poolRows.map((p) => (
                <div key={p.name} className={`pl-poolitem${taken.has(p.name) ? " taken" : ""}`} draggable
                  onDragStart={(e) => { e.dataTransfer.setData("text/plain", p.name); e.dataTransfer.effectAllowed = "move"; }}
                  role="button" tabIndex={0} aria-label={`${p.name}, ${p.team} ${p.pos}. ${taken.has(p.name) ? "Already in your list." : "Press Enter to add to the next empty slot."}`}
                  onClick={() => quickAdd(p)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); quickAdd(p); } }}>
                  <PlayerCard size="xs" interactive={false} player={p.card} />
                </div>
              ))}
              {!poolRows.length && <p className="ax-note">No players match.</p>}
            </div>
            <p className="ax-note">Drop a card here to remove it from your list.</p>
          </aside>
        )}
      </div>

      <div className="pl-actions">
        {isLoggedIn
          ? <button type="button" className="ax-btn" onClick={save} disabled={!filled(payload)}>{meta.saved ? "Saved ✓" : "Save my list"}</button>
          : <p className="ax-note">Playing without an account? <Link to="/login">Sign in</Link> to save and share your list.</p>}
        {isLoggedIn && meta.saved && meta.uid != null && <button type="button" className="ax-btn ghost" onClick={share}>Share link</button>}
        <Link className="ax-btn ghost" to={`${BASE}/community/${kind}`}>Community picks</Link>
        <span className="ax-note">{filled(payload)} / {Object.values(spec.groups).reduce((n, v) => n + v.size, 0)} picked</span>
      </div>
      {meta.err && <p className="ax-result" role="alert">{meta.err}</p>}
      {meta.msg && <p className="ax-note" role="status">{meta.msg}</p>}
      {meta.saved && <Overlap o={meta.overlap} />}

      {picker && pool && (
        <Picker title={`${spec.groups[picker.group].label} — pick #${picker.idx + 1}`}
          players={kind === "all-star" ? pool.players.filter((p) => canPlace(kind, picker.group, p)) : pool.players}
          taken={taken} canClear={!!cur}
          onPick={(p) => { put(picker.group, picker.idx, p.name); setPicker(null); }}
          onClear={() => { change((c) => clearSlot(c, picker.group, picker.idx)); setPicker(null); }}
          onClose={() => setPicker(null)} />
      )}
    </div>
  );
}

// ── Paylaşılan liste ─────────────────────────────────────────────────────────
export function SharedList() {
  const { userId, kind: k } = useParams();
  const kind = LISTS[k] ? k : "mvp";
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let off = false;
    listReq("GET", `/shared/${Number(userId) || 0}/${kind}`).then((x) => { if (!off) setD(x); }).catch((e) => { if (!off) setErr(e.status === 404 ? "This list doesn't exist (or hasn't been saved this season)." : e.message); });
    return () => { off = true; };
  }, [userId, kind]);
  const spec = LISTS[kind];
  return (
    <div className="ax pl">
      <SEO title={`${d ? d.nick + "'s " : ""}${spec.title} prediction`} description="A Primary Arch prediction list — compare it with the model's picks." path={`${BASE}/list/${userId}/${kind}`} noindex />
      <div className="ax-head"><div><p className="ax-eyebrow"><Link to={BASE}>Predictions</Link> · shared list</p><h1>{d ? `${d.nick}'s ${spec.title}` : spec.title}</h1></div></div>
      {err && <p className="ax-result" role="alert">{err}</p>}
      {!d && !err && <p className="ax-note" aria-live="polite">Loading…</p>}
      {d && (
        <>
          <Overlap o={d.overlap} />
          {Object.entries(d.groups).map(([g, row]) => (
            <section key={g} aria-label={spec.groups[g].label}>
              <p className="ax-eyebrow">{spec.groups[g].label}</p>
              <div className="pl-grid">
                {row.map((p, i) => p && (
                  <div key={i} className="pl-slot full"><span className="pl-n" aria-hidden="true">{i + 1}</span><PlayerCard size="xs" interactive={false} player={p.card || { PLAYER_NAME: p.name }} /></div>
                ))}
              </div>
            </section>
          ))}
          <div className="pl-actions"><Link className="ax-btn" to={`${BASE}/mine/${kind}`}>Make your own</Link><Link className="ax-btn ghost" to={`${BASE}/community/${kind}`}>Community picks</Link></div>
        </>
      )}
    </div>
  );
}

// ── Topluluk konsensüsü ──────────────────────────────────────────────────────
export function Community() {
  const { kind: k } = useParams();
  const kind = LISTS[k] ? k : "mvp";
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let off = false;
    listReq("GET", `/consensus/${kind}?limit=30`).then((x) => { if (!off) setD(x); }).catch((e) => { if (!off) setErr(e.message); });
    return () => { off = true; };
  }, [kind]);
  return (
    <div className="ax pl">
      <SEO title="Community predictions" description="What the Primary Arch community picked: vote counts across every saved MVP, All-Star and All-NBA list." path={`${BASE}/community/${kind}`} />
      <div className="ax-head">
        <div><p className="ax-eyebrow"><Link to={BASE}>Predictions</Link> · community</p><h1>Community picks</h1>
          <p className="ax-sub">Vote counts across every saved list this season.</p></div>
        <KindTabs kind={kind} to={(x) => `${BASE}/community/${x}`} />
      </div>
      {err && <p className="ax-result" role="alert">{err}</p>}
      {!d && !err && <p className="ax-note" aria-live="polite">Loading…</p>}
      {d && !d.items.length && <p className="ax-note">No lists saved yet — <Link to={`${BASE}/mine/${kind}`}>be the first</Link>.</p>}
      {d && d.items.length > 0 && (
        <>
          <p className="ax-bar"><span>{d.season} season</span><span>{d.lists} list{d.lists === 1 ? "" : "s"}</span></p>
          <ol className="pr-ladder">
            {d.items.map((p, i) => (
              <li key={p.name}>
                <span className="pr-rank">{i + 1}</span>
                {p.card ? <PlayerCard size="xs" interactive={false} player={p.card} /> : <span />}
                <div className="pr-info"><strong>{p.name}</strong><span className="ax-note">{[p.team, p.pos].filter(Boolean).join(" · ")}</span>
                  <span className="pr-why">avg slot {p.avg_slot}{kind === "mvp" ? ` · ${p.firsts} first-place vote${p.firsts === 1 ? "" : "s"}` : ""}</span></div>
                <span className="pr-score" title="votes">{p.votes}</span><span className="pr-move">votes</span>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
