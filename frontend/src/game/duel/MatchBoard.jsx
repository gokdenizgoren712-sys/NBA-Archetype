import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import useMediaQuery from "../../hooks/useMediaQuery";
import GameCard from "./GameCard";
import TeamBadge from "./TeamBadge";
import {
  TACTICS, TACTIC_BEATS, LINEUP_SIZE, selectReducer, initialSelect, canSubmit, stageOf, nameMap, logLine, openAttackers, openDefenders, isLocked,
  lastQuarter, resultOf, fatigueFor, pairsFor,
} from "./duelModel";

const TACTIC_KEY = { pace_space: "Pace & Space", zone: "Zone", post_up: "Post-up", switch: "Switch" };
const ARCH_COLOR = { Engine: "#fb923c", Ecosystem: "#4ade80", Hub: "#2dd4bf", Connector: "#c084fc", Creator: "#fb7185", Anchor: "#60a5fa", Spacer: "#22d3ee", Finisher: "#a3e635", Force: "#f87171", Initiator: "#FFB11B", Stopper: "#d1d5db", "Rim Runner": "#34d399" };

export default function MatchBoard({ view, opponent, onMove, onStrength, busy, error, onAgain, onEdit }) {
  const { t } = useLang();
  const mobile = useMediaQuery("(max-width: 640px)");
  const [stRaw, setStRaw] = useState({ ...initialSelect(), q: view.quarter });
  const st = stRaw.q === view.quarter ? stRaw : { ...initialSelect(), q: view.quarter };   // yeni çeyrekte seçim kendiliğinden sıfırlanır
  const setSt = (s) => setStRaw({ ...s, q: view.quarter });
  const [seenQ, setSeenQ] = useState(0);
  const [drawer, setDrawer] = useState(false);
  const [strengthRaw, setStrength] = useState({ key: "", v: null });
  const stage = stageOf(view);
  const names = useMemo(() => nameMap(view), [view]);
  const byId = useMemo(() => Object.fromEntries([...(view.deck || []), ...(view.opp_revealed || [])].map((c) => [c.id, c])), [view]);
  const me = view.you;
  const act = (a) => { const r = selectReducer(st, { ...a }, view); setSt(r.state); if (r.move) onMove(r.move); };

  // beşli gücü önizlemesi (sunucudan): lineup fazında seçilen 5, aksi halde sahadaki beşli
  const ids = stage === "lineup" ? st.picked : view.lineup;
  const idKey = ids.join("|");
  useEffect(() => {
    if (ids.length !== LINEUP_SIZE) return undefined;
    let live = true;
    onStrength(ids).then((r) => { if (live) setStrength({ key: idKey, v: r || null }); }).catch(() => {});
    return () => { live = false; };
  }, [idKey]);   // eslint-disable-line react-hooks/exhaustive-deps
  const strengthResp = ids.length === LINEUP_SIZE && strengthRaw.key === idKey ? strengthRaw.v : null;
  const strength = strengthResp?.strength || null;
  // bağ çizgileri / sinerji listesi: lineup fazında seçilen beşlinin önizlemesi, aksi halde sunucu görünümündeki pair_fit
  const pairFit = pairsFor(view, strengthResp);

  const mineRef = useRef(null);
  const res = resultOf(view);
  const lq = lastQuarter(view);
  const showQ = !res && view.quarters.length > seenQ && lq;
  const oppRevealedNow = view.phase === "matchup";
  const oppLineup = oppRevealedNow ? view.opp_lineup.map((id) => byId[id]).filter(Boolean) : [];
  const open = { att: openAttackers(view), def: openDefenders(view) };
  const pairs = view.matchup?.pairs?.[me] || {};            // {rakip hücumcu: benim savunmacım}
  const defOn = Object.fromEntries(Object.entries(pairs).map(([a, d]) => [d, a]));
  const lineupCards = stage === "lineup" ? st.picked.map((id) => byId[id]).filter(Boolean) : view.lineup.map((id) => byId[id]).filter(Boolean);
  const size = mobile ? { opp: "xs", mine: "sm", hand: "xs" } : { opp: "xs", mine: "xs", hand: "xs" };

  const phaseText = stage === "lineup" ? t("duel_phase_lineup") : stage === "matchup" ? t("duel_phase_matchup")
    : stage === "waiting" ? (view.phase === "matchup" ? t("duel_phase_wait_match") : t("duel_phase_wait_opp")) : t("duel_phase_done");

  if (res) return <ResultPanel view={view} res={res} byId={byId} opponent={opponent} onAgain={onAgain} onEdit={onEdit} t={t} />;

  const dragStart = (id) => (e) => { e.dataTransfer.setData("text/plain", id); e.dataTransfer.effectAllowed = "move"; setSt((s) => ({ ...s, sel: id })); };
  const dropOn = (attacker) => (e) => { e.preventDefault(); const d = e.dataTransfer.getData("text/plain"); act({ type: "drop", defender: d, attacker }); };

  return (
    <div className={`duel-match${mobile ? " mobile" : ""}`}>
      <header className="duel-score" aria-live="polite">
        <div className="duel-team"><b>{t("duel_you")}</b><span className="duel-pts">{view.score[me]}</span></div>
        <div className="duel-qtr">{t("duel_quarter")} {Math.min(view.quarter, 4)}{view.quarter > 4 ? ` · OT${view.quarter - 4}` : ""}<small>{phaseText}</small></div>
        <div className="duel-team opp"><span className="duel-pts">{view.score[1 - me]}</span><b>{opponent?.name}</b><TeamBadge team={opponent} size={34} /></div>
      </header>

      <div className="duel-grid">
        {!mobile && <SynergyPanel strength={strength} lq={lq} me={me} pairs={pairFit} names={names} t={t} />}

        <section className="duel-field" aria-label={t("duel_field")}>
          <div className="duel-row-opp" aria-label={t("duel_opp_lineup")}>
            {oppLineup.length ? oppLineup.map((c) => {
              const defender = pairs[c.id]; const canTarget = stage === "matchup" && open.att.includes(c.id);
              return (
                <GameCard key={c.id} card={c} size={size.opp} locked={isLocked(view, c.id)} tag={defender ? `vs ${names[defender]}` : undefined}
                  selected={!!defender} disabled={stage === "matchup" && !canTarget && !defender}
                  onClick={stage === "matchup" ? () => act({ type: "pickAttacker", id: c.id }) : undefined}
                  onDragOver={canTarget ? (e) => e.preventDefault() : undefined} onDrop={canTarget ? dropOn(c.id) : undefined}
                  className={canTarget && st.sel ? "target" : ""} />
              );
            }) : Array.from({ length: LINEUP_SIZE }, (_, i) => <div key={i} className={`duel-back ${mobile ? "xs" : "sm"}`} aria-hidden="true">?</div>)}
            {!oppRevealedNow && <span className={`duel-sub${view.opp_submitted ? " ok" : ""}`}>{view.opp_submitted ? t("duel_opp_ready") : t("duel_opp_thinking")}</span>}
          </div>

          <div className="duel-mid" aria-live="polite">
            {stage === "lineup" && <p>{t("duel_pick_hint")} <b>{st.picked.length}/{LINEUP_SIZE}</b></p>}
            {stage === "matchup" && <p>{t("duel_match_hint")}{st.sel ? ` — ${names[st.sel]} →` : ""}</p>}
            {stage === "waiting" && <p>{phaseText}</p>}
            {error && <p className="duel-err" role="alert">{error}</p>}
          </div>

          <div className="duel-row-mine" aria-label={t("duel_your_lineup")} ref={mineRef}>
            <BondLayer rowRef={mineRef} pairs={pairFit} lineupIds={lineupCards.map((c) => c.id)} byId={byId} t={t} />
            {Array.from({ length: LINEUP_SIZE }, (_, i) => {
              const c = lineupCards[i];
              if (!c) return <div key={`s${i}`} className={`duel-slot-empty ${mobile ? "sm" : "sm"}`}>{i + 1}</div>;
              const isDef = stage === "matchup" && open.def.includes(c.id);
              return (
                <div key={c.id} className="duel-mine-cell">
                  <GameCard card={c} size={size.mine} glow={c.rarity === "legend"} className="duel-in"
                    selected={st.sel === c.id} disabled={stage === "matchup" && !isDef && !defOn[c.id]}
                    tag={defOn[c.id] ? `on ${names[defOn[c.id]]}` : undefined}
                    fatigue={fatigueFor(view, c.id)} fouls={view.fouls?.[c.id] || 0}
                    onClick={stage === "lineup" ? () => act({ type: "toggle", id: c.id }) : isDef ? () => act({ type: "pickDefender", id: c.id }) : undefined}
                    draggable={!mobile && isDef && view.matchup?.your_turn} onDragStart={dragStart(c.id)} />
                </div>
              );
            })}
          </div>

          {stage === "lineup" && (
            <div className="duel-tactics" role="group" aria-label={t("duel_tactic")}>
              {TACTICS.map((k) => (
                <button key={k} type="button" className={st.tactic === k ? "on" : ""} aria-pressed={st.tactic === k} onClick={() => act({ type: "tactic", tactic: k })}
                  title={`${TACTIC_KEY[k]} beats ${TACTIC_KEY[TACTIC_BEATS[k]]}`}>
                  <b>{TACTIC_KEY[k]}</b><small>{t("duel_beats")} {TACTIC_KEY[TACTIC_BEATS[k]]}</small>
                </button>
              ))}
              <button type="button" className="ax-btn duel-submit" disabled={!canSubmit(st, view) || busy} onClick={() => act({ type: "submit" })}>{t("duel_submit")}</button>
            </div>
          )}

          <Hand view={view} stage={stage} st={st} act={act} size={size.hand} mobile={mobile} drawer={drawer} setDrawer={setDrawer} t={t} />
        </section>

        {!mobile && <LogPanel view={view} names={names} t={t} />}
      </div>

      {mobile && <><SynergyPanel strength={strength} lq={lq} me={me} pairs={pairFit} names={names} t={t} compact /><LogPanel view={view} names={names} t={t} compact /></>}

      {showQ && <QuarterOverlay lq={lq} me={me} byId={byId} names={names} onClose={() => setSeenQ(view.quarters.length)} t={t} />}
    </div>
  );
}

/** Beşli içi en uyumlu ≤3 ikili (sunucu pair_fit): kartlar arasında yay + "Fit NN" etiketi. Konum DOM'dan ölçülür. */
function BondLayer({ rowRef, pairs, lineupIds, byId, t }) {
  const [boxes, setBoxes] = useState({ w: 0, h: 0, pos: {} });
  const key = lineupIds.join("|");
  useLayoutEffect(() => {
    const row = rowRef.current;
    if (!row) return undefined;
    const measure = () => {
      const r = row.getBoundingClientRect(); const pos = {};
      row.querySelectorAll("[data-card]").forEach((el) => { const b = el.getBoundingClientRect(); pos[el.dataset.card] = { x: b.left - r.left + b.width / 2, y: b.top - r.top, h: b.height }; });
      setBoxes({ w: r.width, h: r.height, pos });
    };
    measure();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    ro?.observe(row); window.addEventListener("resize", measure);
    return () => { ro?.disconnect(); window.removeEventListener("resize", measure); };
  }, [key, rowRef]);
  const drawn = pairs.filter((p) => boxes.pos[p.a] && boxes.pos[p.b]).slice(0, 3);
  if (!drawn.length || !boxes.w) return null;
  return (
    <svg className="duel-bonds" width={boxes.w} height={boxes.h} style={{ top: 0 }} aria-hidden="true">
      {drawn.map((p, i) => {
        const a = boxes.pos[p.a]; const b = boxes.pos[p.b]; const y = a.y + 2; const mid = (a.x + b.x) / 2; const lift = 9 + Math.abs(a.x - b.x) * 0.06;   // yay kartların ÜST kenarında (isim/istatistik okunur kalır)
        const ca = ARCH_COLOR[byId[p.a]?.primary_arch] || "#999"; const cb = ARCH_COLOR[byId[p.b]?.primary_arch] || "#999";
        return (
          <g key={`${p.a}-${p.b}`}>
            <defs><linearGradient id={`bond-${i}`} gradientUnits="userSpaceOnUse" x1={a.x} x2={b.x} y1="0" y2="0"><stop offset="0" stopColor={ca} /><stop offset="1" stopColor={cb} /></linearGradient></defs>
            <path d={`M${a.x} ${y} Q${mid} ${y - lift} ${b.x} ${y}`} fill="none" stroke={`url(#bond-${i})`} strokeWidth="3" strokeLinecap="round" opacity=".95" />
            <g transform={`translate(${mid} ${y - lift / 2 - 3})`}>
              <rect x="-26" y="-9" width="52" height="16" rx="8" fill="rgba(0,0,0,.78)" /><text x="0" y="3" textAnchor="middle" fontSize="10" fontWeight="700" fill="#fff" fontFamily="inherit">{t("duel_pair_fit")} {Math.round(p.affinity * 100)}</text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}

function Hand({ view, stage, st, act, size, mobile, drawer, setDrawer, t }) {
  const benched = new Set(view.benched || []);
  const onCourt = new Set(stage === "lineup" ? st.picked : view.lineup);   // sahadakiler elde tekrarlanmaz
  const cards = (view.deck || []).filter((c) => !onCourt.has(c.id));
  const body = (
    <div className="duel-hand-cards">
      {cards.map((c) => (
        <GameCard key={c.id} card={c} size={size} disabled={benched.has(c.id) || stage !== "lineup"} fatigue={stage === "lineup" ? fatigueFor(view, c.id) : undefined} fouls={view.fouls?.[c.id] || 0}
          tag={benched.has(c.id) ? t("duel_benched") : undefined}
          onClick={stage === "lineup" && !benched.has(c.id) ? () => act({ type: "toggle", id: c.id }) : undefined} />
      ))}
    </div>
  );
  if (!mobile) return <div className="duel-hand" aria-label={t("duel_hand")}><p className="ax-eyebrow">{t("duel_hand")}</p>{body}</div>;
  return (
    <div className={`duel-drawer${drawer ? " open" : ""}`}>
      <button type="button" className="ax-btn ghost duel-drawer-btn" aria-expanded={drawer} onClick={() => setDrawer(!drawer)}>{drawer ? t("duel_hide_hand") : t("duel_show_hand")}</button>
      {drawer && body}
    </div>
  );
}

function SynergyPanel({ strength, lq, me, pairs = [], names = {}, t, compact }) {
  const s = strength || lq?.strength?.[me];
  const rows = s ? [[t("duel_fit"), `×${s.mult?.toFixed?.(2) ?? s.mult}`], [t("duel_power"), Math.round((s.power ?? 0) * 100)], [t("duel_chem"), Math.round(s.chem ?? 0)], [t("duel_affinity"), (s.affinity ?? 0).toFixed(2)]] : [];
  return (
    <aside className={`duel-syn${compact ? " compact" : ""}`} aria-label={t("duel_synergy")}>
      <h3>{t("duel_synergy")}</h3>
      {s ? <>
        <dl>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        {s.pillars && <ul className="duel-pillars">{Object.entries(s.pillars).slice(0, 5).map(([k, v]) => (
          <li key={k}><span>{k}</span><i style={{ width: `${Math.max(4, Math.min(100, Math.round((typeof v === "number" ? v : v?.score ?? 0) * 100)))}%` }} /></li>
        ))}</ul>}
      </> : <p className="ax-note">{t("duel_syn_empty")}</p>}
      {pairs.length > 0 && (
        <>
          <h4>{t("duel_best_pairs")}</h4>
          <ul className="duel-pairs">{pairs.map((p) => <li key={`${p.a}-${p.b}`}><span>{names[p.a]} + {names[p.b]}</span><b>{t("duel_pair_fit")} {Math.round(p.affinity * 100)}</b></li>)}</ul>
        </>
      )}
    </aside>
  );
}

function LogPanel({ view, names, t, compact }) {
  const rows = [...view.log].slice(-40).reverse();
  return (
    <aside className={`duel-log${compact ? " compact" : ""}`} aria-label={t("duel_log")}>
      <h3>{t("duel_log")}</h3>
      {rows.length === 0 ? <p className="ax-note">{t("duel_log_empty")}</p> : (
        <ol>{rows.map((e, i) => <li key={`${e.q}-${i}-${e.shooter}`} className={e.side === view.you ? "mine" : "theirs"}><small>Q{e.q}</small> {logLine(e, names, view.you)}</li>)}</ol>
      )}
    </aside>
  );
}

function QuarterOverlay({ lq, me, byId, names, onClose, t }) {
  const mvp = lq.mvp && byId[lq.mvp.card];
  return (
    <div className="duel-overlay" role="dialog" aria-modal="true" aria-label={`${t("duel_quarter")} ${lq.q}`}>
      <div className="ax-result duel-qend">
        <p className="ax-eyebrow">{lq.ot ? `OT${lq.q - 4}` : `${t("duel_quarter")} ${lq.q}`} · {t("duel_final_q")}</p>
        <div className="ax-score">{lq.pts[me]} – {lq.pts[1 - me]}</div>
        {mvp && <><p className="ax-note">{t("duel_q_mvp")}: <b>{names[lq.mvp.card]}</b></p><div className="duel-mvp"><GameCard card={mvp} size="lg" glow /></div></>}
        <div className="ax-actions"><button type="button" className="ax-btn" autoFocus onClick={onClose}>{t("duel_continue")}</button></div>
      </div>
    </div>
  );
}

function ResultPanel({ view, res, byId, opponent, onAgain, onEdit, t }) {
  const mvp = view.mvp && byId[view.mvp.card];
  return (
    <div className="ax-result duel-result" role="status">
      <p className="ax-eyebrow">{res.won ? t("duel_win") : t("duel_loss")}</p>
      <div className="ax-score">{res.you} – {res.opp}</div>
      <p className="ax-note">{res.won ? "+" : ""}{res.diff} {t("duel_vs")} {opponent?.name}</p>
      <ol className="duel-qtable" aria-label={t("duel_quarters")}>
        {view.quarters.map((q) => <li key={q.q}><small>{q.ot ? `OT${q.q - 4}` : `Q${q.q}`}</small> {q.pts[view.you]}–{q.pts[1 - view.you]}</li>)}
      </ol>
      {mvp && <><p className="ax-note">{t("duel_mvp")}: <b>{mvp.name}</b></p><div className="duel-mvp"><GameCard card={mvp} size="lg" glow /></div></>}
      {res.seed && <p className="ax-note">{t("duel_seed")}: <code>{res.seed}</code></p>}
      <div className="ax-actions">
        <button type="button" className="ax-btn" onClick={onAgain}>{t("duel_again")}</button>
        <button type="button" className="ax-btn ghost" onClick={onEdit}>{t("duel_edit_deck")}</button>
      </div>
    </div>
  );
}
