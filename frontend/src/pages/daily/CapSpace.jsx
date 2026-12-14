import { useCallback, useEffect, useMemo, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import PlayerCard from "../../components/PlayerCard";
import { arcadeReq, shareText } from "../../lib/arcade";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAME = "cap-space";
const PICKS = 5;
const BAND_LABEL = { bench: "Bench", rotation: "Rotation", starter: "Starter", star: "Star", superstar: "Superstar" };

/* Kalan bütçe / seçim durumu (saf — testlerde kaynak olarak doğrulanır). */
export function budgetState(cards, picked, budget) {
  const by = new Map(cards.map((c) => [c.id, c]));
  const spent = picked.reduce((s, id) => s + (by.get(id)?.salary || 0), 0);
  return { spent, left: budget - spent, over: spent > budget, full: picked.length === PICKS, ready: picked.length === PICKS && spent <= budget };
}

function Tile({ c, on, disabled, onToggle }) {
  return (
    <button type="button" className={`cs-tile${on ? " on" : ""}`} aria-pressed={on} disabled={disabled && !on} onClick={() => onToggle(c.id)}
      aria-label={`${c.name}, ${c.pos}, ${c.arch}, costs ${c.salary} dollars. Offense ${c.off}, defense ${c.dfn}, chemistry ${c.chem}.`}>
      <span className="cs-card"><PlayerCard size="xs" interactive={false} player={c.card} /></span>
      <span className="cs-price" aria-hidden="true">${c.salary}</span>
      <span className="cs-stats" aria-hidden="true">{c.off}<i>OFF</i> {c.dfn}<i>DEF</i> {c.chem}<i>CHM</i></span>
    </button>
  );
}

function Result({ r, day }) {
  const [msg, setMsg] = useState("");
  const share = async () => { const s = await shareText(r.share); setMsg(s === "copied" ? "Copied to clipboard." : s === "failed" ? "Couldn't share — copy it manually." : ""); };
  const m = r.margin;
  return (
    <section className="ax-result cs-result" aria-live="polite">
      <p className="ax-eyebrow">{r.already_played ? "You already played today" : "Final"}</p>
      <p className="cs-score"><strong>{r.score}</strong><span>/100</span></p>
      <p className="cs-sub">Spent ${r.spent} of ${r.budget} · {m >= 0 ? "beat" : "lost to"} today's house five by {Math.abs(m).toFixed(1)} {Math.abs(m) === 1 ? "point" : "points"} on average</p>
      {r.rank && <p className="ax-note">Rank {r.rank.place} of {r.rank.of} today</p>}
      <p className="ax-eyebrow cs-h">Your five</p>
      <div className="cs-row">{r.picks.map((c) => <div key={c.id} className="cs-mini"><span className="cs-card"><PlayerCard size="xs" interactive={false} player={c.card} /></span><span className="cs-price">${c.salary}</span></div>)}</div>
      <p className="ax-eyebrow cs-h">The house five</p>
      <div className="cs-row">{r.house.map((c) => <div key={c.id} className="cs-mini"><span className="cs-card"><PlayerCard size="xs" interactive={false} player={c.card} /></span></div>)}</div>
      <p className="ax-eyebrow cs-h">How other approaches scored</p>
      <ul className="cs-strat">
        <li className="you"><span>You</span><span className="cs-bar"><b style={{ width: `${r.score}%` }} /></span><em>{r.score}</em></li>
        {r.strategies.map((s) => <li key={s.key}><span>{s.label}</span><span className="cs-bar"><b style={{ width: `${s.score}%` }} /></span><em>{s.score}</em></li>)}
      </ul>
      <div className="ax-actions">
        <button type="button" className="ax-btn" onClick={share}>Share result</button>
        {msg && <span className="ax-note" role="status">{msg}</span>}
      </div>
      <Leaderboard game={GAME} day={day} mode="daily" />
    </section>
  );
}

export default function CapSpace() {
  const [t, setT] = useState(null);
  const [err, setErr] = useState("");
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);

  const load = useCallback(async () => {
    try { setT(await arcadeReq("GET", "/capspace/today")); setErr(""); }
    catch (e) { setErr(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {                                   // tahta hesaplanırken (ilk istek, gün başı) kısa aralıkla yokla
    if (!t || t.ready) return undefined;
    const id = setTimeout(load, (t.retry_after || 4) * 1000);
    return () => clearTimeout(id);
  }, [t, load]);

  const cards = useMemo(() => (t?.bands || []).flatMap((b) => b.cards), [t]);
  const bs = budgetState(cards, picked, t?.budget || 0);
  const pct = t?.budget ? Math.min(100, (bs.spent / t.budget) * 100) : 0;
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < PICKS ? [...p, id] : p));
  const result = res || (t?.played ? t.result : null);

  const submit = async () => {
    setBusy(true); setErr("");
    try { setRes(await arcadeReq("POST", "/capspace/submit", { body: { ids: picked } })); }
    catch (e) { setErr(e.message); }
    setBusy(false);
  };

  return (
    <div className="ax cs">
      <SEO title="Cap Space — daily NBA salary-cap game" description="Five salary tiers, 25 cards, one budget. Pick any five players under the cap and see how they play against today's house team." path="/basketball/game/cap-space" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games</p>
          <h1>Cap Space</h1>
          <p className="ax-sub">25 cards in five salary tiers and one budget. Pick any five without going over — stars cost more, depth keeps you under the cap. Your five plays today's house team 20 times.</p>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}
      {t && !t.ready && <div className="ax-result" role="status"><p className="ax-eyebrow">Today's board</p><p className="dd-offer-text">{t.error ? "Today's board couldn't be built yet — retrying…" : "Building today's board… this can take up to a minute the first time each day."}</p></div>}

      {t?.ready && result && <Result r={result} day={t.day} />}

      {t?.ready && !result && (
        <>
          <div className="cs-budget" role="group" aria-label="Budget">
            <div className="cs-budget-top">
              <span><strong>${bs.spent}</strong> of ${t.budget} spent</span>
              <span className={bs.over ? "bad" : ""}>{bs.over ? `$${-bs.left} over` : `$${bs.left} left`}</span>
              <span>{picked.length}/{PICKS} picked</span>
            </div>
            <div className={`cs-meter${bs.over ? " over" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={t.budget} aria-valuenow={bs.spent}><b style={{ width: `${pct}%` }} /></div>
          </div>

          {t.bands.map((b) => {
            const sal = b.cards.map((c) => c.salary);
            return (
              <section key={b.key} className="cs-band" aria-label={`${BAND_LABEL[b.key]} tier`}>
                <h2 className="ax-eyebrow">{BAND_LABEL[b.key]} · ${Math.min(...sal)}–${Math.max(...sal)}</h2>
                <div className="cs-grid">
                  {b.cards.map((c) => <Tile key={c.id} c={c} on={picked.includes(c.id)} disabled={picked.length >= PICKS} onToggle={toggle} />)}
                </div>
              </section>
            );
          })}

          <div className="cs-dock">
            <span className={bs.over ? "bad" : ""}>{picked.length < PICKS ? `Pick ${PICKS - picked.length} more` : bs.over ? `Over budget by $${-bs.left}` : `$${bs.left} left — ready`}</span>
            <button type="button" className="ax-btn" disabled={!bs.ready || busy} onClick={submit}>{busy ? "Playing…" : "Lock in my five"}</button>
          </div>
        </>
      )}
    </div>
  );
}
