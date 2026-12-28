import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import useMediaQuery from "../../hooks/useMediaQuery";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
import PlayerCard from "../../components/PlayerCard";
import { shareText } from "../../lib/arcade";
import { LISTS, STARTERS, canPlace, clearSlot, emptyPayload, filled, filterPool, firstEmpty, listReq, locate, placeAt, shareUrl } from "../../lib/predictions";
import "./arcade.css";

const BASE = "/basketball/game/predictions";
const KIND_TABS = ["mvp", "all-star", "all-nba"];
// Grup etiketi anahtarı: top → liste, East/West → konferans, first/second/third → takım.
const grpKey = (g) => (g === "top" ? "gm.pr.grp.top" : g === "East" || g === "West" ? `gm.pr.conf.${g}` : `gm.pr.team.${g}`);
const POS = ["PG", "SG", "SF", "PF", "C"];
const useFine = () => useMediaQuery("(min-width: 900px) and (hover: hover) and (pointer: fine)");

function KindTabs({ kind, to }) {
  const { t } = useLang();
  const nav = useNavigate();
  return (
    <div className="ax-tabs" role="group" aria-label={t("gm.pr.type_aria")}>
      {KIND_TABS.map((k) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => nav(to(k))}>{t(`gm.pr.tab.${k}`)}</button>)}
    </div>
  );
}

function Overlap({ o }) {
  const { t } = useLang();
  if (!o) return null;
  return (
    <p className="pl-overlap" role="status">
      {rich(t("gm.pr.overlap", { common: o.common, total: o.total, exact: o.exact }), { pct: <strong>{o.pct}%</strong> })}
    </p>
  );
}

/** Bir slot: dolu → kart (masaüstünde sürüklenebilir), boş → "+". Tıkla/Enter → seçici. */
function Slot({ n, label, info, fine, onOpen, onDropName, onClear }) {
  const { t } = useLang();
  const [over, setOver] = useState(false);
  const aria = info ? t("gm.pr.slot_full", { label, n, name: info.name }) : t("gm.pr.slot_empty", { label, n });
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
      {info && <button type="button" className="pl-x" aria-label={t("gm.pr.remove", { name: info.name })} onClick={onClear}>×</button>}
    </div>
  );
}

function Picker({ title, players, taken, onPick, onClose, onClear, canClear }) {
  const { t } = useLang();
  const [f, setF] = useState({ q: "", pos: "", arch: "", team: "" });
  const ref = useRef(null);
  useEffect(() => { ref.current?.focus(); const k = (e) => e.key === "Escape" && onClose(); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, [onClose]);
  const rows = useMemo(() => filterPool(players, f).slice(0, 80), [players, f]);
  return (
    <div className="pl-sheetbg" onClick={onClose}>
      <div className="pl-sheet" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="pl-sheethead"><strong>{title}</strong><button type="button" className="ax-btn ghost" onClick={onClose}>{t("gm.pr.close")}</button></div>
        <input ref={ref} className="pl-input" type="search" placeholder={t("gm.pr.search_ph")} value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} aria-label={t("gm.pr.search_aria")} />
        <Filters players={players} f={f} setF={setF} />
        <ul className="pl-rows">
          {rows.map((p) => (
            <li key={p.name}>
              <button type="button" disabled={false} onClick={() => onPick(p)}>
                <strong>{p.name}</strong><span className="ax-note">{p.team} · {p.pos} · {p.arch}</span>
                {taken.has(p.name) && <em className="ax-note">{t("gm.pr.in_list")}</em>}
              </button>
            </li>
          ))}
          {!rows.length && <li className="ax-note">{t("gm.pr.no_match")}</li>}
        </ul>
        {canClear && <button type="button" className="ax-btn ghost" onClick={onClear}>{t("gm.pr.clear_slot")}</button>}
      </div>
    </div>
  );
}

function Filters({ players, f, setF }) {
  const { t } = useLang();
  const teams = useMemo(() => [...new Set(players.map((p) => p.team))].sort(), [players]);
  const archs = useMemo(() => [...new Set(players.map((p) => p.arch))].sort(), [players]);
  const sel = (key, label, opts) => (
    <select aria-label={label} value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}>
      <option value="">{label}</option>{opts.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
  return <div className="pl-filters">{sel("pos", t("gm.pr.f_pos"), POS)}{sel("arch", t("gm.pr.f_arch"), archs)}{sel("team", t("gm.pr.f_team"), teams)}</div>;
}

export default function PredictionLists() {
  const { kind: k } = useParams();
  const kind = LISTS[k] ? k : "mvp";
  return <Builder key={kind} kind={kind} />;
}

function Builder({ kind }) {
  const { t } = useLang();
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
    if (!canPlace(kind, group, p)) { setMeta((m) => ({ ...m, err: t(`gm.pr.conf_err.${p.conf}`, { name: p.name }) })); return; }
    change((cur) => placeAt(cur, group, idx, name));
  };
  const dropToPool = (e) => { e.preventDefault(); const nm = e.dataTransfer.getData("text/plain"); const at = nm && locate(payload, nm); if (at) change((cur) => clearSlot(cur, at[0], at[1])); };
  const quickAdd = (p) => { if (taken.has(p.name)) return; const at = firstEmpty(kind, payload, p); if (at) put(at[0], at[1], p.name); else setMeta((m) => ({ ...m, err: t("gm.pr.no_slot") })); };

  const save = async () => {
    setMeta((m) => ({ ...m, err: null, msg: null }));
    try {
      const r = await listReq("PUT", `/mine/${kind}`, { payload });
      setMeta((m) => ({ ...m, uid: r.user_id, overlap: r.overlap, saved: true, msg: t("gm.pr.saved_msg") }));
    } catch (e) { setMeta((m) => ({ ...m, err: e.message })); }
  };
  const share = async () => { const url = shareUrl(window.location.origin, meta.uid, kind); const r = await shareText(t("gm.pr.share_text", { title: listTitle, url })); setMeta((m) => ({ ...m, msg: r === "copied" ? t("gm.pr.link_copied") : m.msg })); };

  const poolRows = useMemo(() => filterPool(pool?.players || [], pf).slice(0, 120), [pool, pf]);
  const info = (g, i) => { const n = payload[g][i]; return n ? (byName[n] || { name: n, card: { PLAYER_NAME: n } }) : null; };
  const cur = picker && payload[picker.group][picker.idx];
  const listTitle = t(`gm.pr.list.${kind}`);
  const label = (g) => (kind === "mvp" ? t("gm.pr.label_rank") : t("gm.pr.label_slot", { group: t(grpKey(g)) }));

  return (
    <div className="ax pl">
      <SEO title={t("gm.pr.seo_my", { title: listTitle })} description={t("gm.pr.seo_my_desc")} path={`${BASE}/mine/${kind}`} noindex />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{rich(t("gm.pr.eyebrow_my"), { link: <Link to={BASE}>{t("gm.pr.h1")}</Link> })}</p>
          <h1>{listTitle}</h1>
          <p className="ax-sub">{fine ? t("gm.pr.sub_fine") : t("gm.pr.sub_touch")}</p>
        </div>
        <KindTabs kind={kind} to={(k) => `${BASE}/mine/${k}`} />
      </div>
      {pool?.message && <p className="ax-note" role="note">{pool.message}</p>}

      <div className={`pl-layout${fine ? " withpool" : ""}`}>
        <div className="pl-groups">
          {Object.entries(spec.groups).map(([g, v]) => (
            <section key={g} aria-label={t(grpKey(g))}>
              <p className="ax-eyebrow">{kind === "all-star" ? t("gm.pr.starters_note", { label: t(grpKey(g)) }) : t(grpKey(g))}</p>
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
          <aside className="pl-pool" aria-label={t("gm.pr.pool_aria")} onDragOver={(e) => e.preventDefault()} onDrop={dropToPool}>
            <input className="pl-input" type="search" placeholder={t("gm.pr.pool_ph")} aria-label={t("gm.pr.pool_aria_search")} value={pf.q} onChange={(e) => setPf({ ...pf, q: e.target.value })} />
            <Filters players={pool?.players || []} f={pf} setF={setPf} />
            <div className="pl-poolgrid">
              {poolRows.map((p) => (
                <div key={p.name} className={`pl-poolitem${taken.has(p.name) ? " taken" : ""}`} draggable
                  onDragStart={(e) => { e.dataTransfer.setData("text/plain", p.name); e.dataTransfer.effectAllowed = "move"; }}
                  role="button" tabIndex={0} aria-label={t("gm.pr.pool_item", { name: p.name, team: p.team, pos: p.pos, state: taken.has(p.name) ? t("gm.pr.pool_taken") : t("gm.pr.pool_add") })}
                  onClick={() => quickAdd(p)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); quickAdd(p); } }}>
                  <PlayerCard size="xs" interactive={false} player={p.card} />
                </div>
              ))}
              {!poolRows.length && <p className="ax-note">{t("gm.pr.no_match")}</p>}
            </div>
            <p className="ax-note">{t("gm.pr.drop_hint")}</p>
          </aside>
        )}
      </div>

      <div className="pl-actions">
        {isLoggedIn
          ? <button type="button" className="ax-btn" onClick={save} disabled={!filled(payload)}>{meta.saved ? t("gm.pr.saved_check") : t("gm.pr.save")}</button>
          : <p className="ax-note">{rich(t("gm.pr.guest"), { link: <Link to="/login">{t("gm.pr.guest_link")}</Link> })}</p>}
        {isLoggedIn && meta.saved && meta.uid != null && <button type="button" className="ax-btn ghost" onClick={share}>{t("gm.pr.share_link")}</button>}
        <Link className="ax-btn ghost" to={`${BASE}/community/${kind}`}>{t("gm.pr.community")}</Link>
        <span className="ax-note">{t("gm.pr.picked", { n: filled(payload), total: Object.values(spec.groups).reduce((n, v) => n + v.size, 0) })}</span>
      </div>
      {meta.err && <p className="ax-result" role="alert">{meta.err}</p>}
      {meta.msg && <p className="ax-note" role="status">{meta.msg}</p>}
      {meta.saved && <Overlap o={meta.overlap} />}

      {picker && pool && (
        <Picker title={t("gm.pr.picker_title", { group: t(grpKey(picker.group)), n: picker.idx + 1 })}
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
  const { t } = useLang();
  const { userId, kind: k } = useParams();
  const kind = LISTS[k] ? k : "mvp";
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let off = false;
    listReq("GET", `/shared/${Number(userId) || 0}/${kind}`).then((x) => { if (!off) setD(x); }).catch((e) => { if (!off) setErr(e.status === 404 ? "__404" : e.message); });
    return () => { off = true; };
  }, [userId, kind]);
  const spec = LISTS[kind];
  const listTitle = t(`gm.pr.list.${kind}`);
  return (
    <div className="ax pl">
      <SEO title={d ? t("gm.pr.shared_seo", { nick: d.nick, title: listTitle }) : t("gm.pr.seo_my", { title: listTitle })} description={t("gm.pr.shared_desc")} path={`${BASE}/list/${userId}/${kind}`} noindex />
      <div className="ax-head"><div><p className="ax-eyebrow">{rich(t("gm.pr.shared_eyebrow"), { link: <Link to={BASE}>{t("gm.pr.h1")}</Link> })}</p><h1>{d ? t("gm.pr.shared_h1", { nick: d.nick, title: listTitle }) : listTitle}</h1></div></div>
      {err && <p className="ax-result" role="alert">{err === "__404" ? t("gm.pr.shared_404") : err}</p>}
      {!d && !err && <p className="ax-note" aria-live="polite">{t("gm.pr.loading")}</p>}
      {d && (
        <>
          <Overlap o={d.overlap} />
          {Object.entries(d.groups).map(([g, row]) => (
            <section key={g} aria-label={t(grpKey(g))}>
              <p className="ax-eyebrow">{t(grpKey(g))}</p>
              <div className="pl-grid">
                {row.map((p, i) => p && (
                  <div key={i} className="pl-slot full"><span className="pl-n" aria-hidden="true">{i + 1}</span><PlayerCard size="xs" interactive={false} player={p.card || { PLAYER_NAME: p.name }} /></div>
                ))}
              </div>
            </section>
          ))}
          <div className="pl-actions"><Link className="ax-btn" to={`${BASE}/mine/${kind}`}>{t("gm.pr.make_own")}</Link><Link className="ax-btn ghost" to={`${BASE}/community/${kind}`}>{t("gm.pr.community")}</Link></div>
        </>
      )}
    </div>
  );
}

// ── Topluluk konsensüsü ──────────────────────────────────────────────────────
export function Community() {
  const { t, tp } = useLang();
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
      <SEO title={t("gm.pr.c_seo_title")} description={t("gm.pr.c_seo_desc")} path={`${BASE}/community/${kind}`} />
      <div className="ax-head">
        <div><p className="ax-eyebrow">{rich(t("gm.pr.c_eyebrow"), { link: <Link to={BASE}>{t("gm.pr.h1")}</Link> })}</p><h1>{t("gm.pr.c_h1")}</h1>
          <p className="ax-sub">{t("gm.pr.c_sub")}</p></div>
        <KindTabs kind={kind} to={(x) => `${BASE}/community/${x}`} />
      </div>
      {err && <p className="ax-result" role="alert">{err}</p>}
      {!d && !err && <p className="ax-note" aria-live="polite">{t("gm.pr.loading")}</p>}
      {d && !d.items.length && <p className="ax-note">{rich(t("gm.pr.c_none"), { link: <Link to={`${BASE}/mine/${kind}`}>{t("gm.pr.c_first")}</Link> })}</p>}
      {d && d.items.length > 0 && (
        <>
          <p className="ax-bar"><span>{t("gm.pr.season_bar", { season: d.season })}</span><span>{tp("gm.pr.c_lists", d.lists)}</span></p>
          <ol className="pr-ladder">
            {d.items.map((p, i) => (
              <li key={p.name}>
                <span className="pr-rank">{i + 1}</span>
                {p.card ? <PlayerCard size="xs" interactive={false} player={p.card} /> : <span />}
                <div className="pr-info"><strong>{p.name}</strong><span className="ax-note">{[p.team, p.pos].filter(Boolean).join(" · ")}</span>
                  <span className="pr-why">{t("gm.pr.c_avg", { a: p.avg_slot })}{kind === "mvp" ? tp("gm.pr.c_firsts", p.firsts) : ""}</span></div>
                <span className="pr-score" title={t("gm.pr.c_votes")}>{p.votes}</span><span className="pr-move">{t("gm.pr.c_votes")}</span>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
