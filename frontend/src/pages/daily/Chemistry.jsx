import { useEffect, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useAuth } from "../../contexts/AuthContext";
import PlayerCard from "../../components/PlayerCard";
import { arcadeReq, newSeed, playedToday, readGame, recordDaily, shareText } from "../../lib/arcade";
import { codeFromSearch } from "../../lib/rooms";
import ChemistryDraft from "./ChemistryDraft";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAME = "chemistry";

function Five({ title, five, accent }) {
  return (
    <div className={`ch-five${accent ? " best" : ""}`}>
      <p className="ax-eyebrow">{title} · {five.archetypes}/5 archetypes</p>
      <div className="ch-row">
        {five.players.map((p) => <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} />)}
      </div>
      <p className="ax-note">Lineup score {Math.round(five.score * 100)}</p>
    </div>
  );
}

function Pairs({ title, pairs, kind }) {
  return (
    <div className={`ch-pairs ${kind}`}>
      <p className="ax-eyebrow">{title}</p>
      {pairs.map((p) => (
        <p key={`${p.a}-${p.b}`} className="ch-pair">
          <strong>{p.a}</strong> + <strong>{p.b}</strong>
          <span className="ax-note"> {p.archs[0]} × {p.archs[1]} · fit {Math.round(p.fit * 100)}</span>
        </p>
      ))}
    </div>
  );
}

export default function Chemistry() {
  // Davet bağlantısı (?room=KOD) doğrudan Multiplayer sekmesini açar.
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "multi" : "daily"));
  const [seed, setSeed] = useState(() => newSeed());
  if (mode === "multi") {
    return <ChemistryDraft tabs={(
      <div className="ax-tabs" role="group" aria-label="Mode">
        <button type="button" aria-pressed={false} onClick={() => setMode("daily")}>Daily</button>
        <button type="button" aria-pressed={false} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>Practice</button>
        <button type="button" aria-pressed onClick={() => setMode("multi")}>Multiplayer</button>
      </div>
    )} />;
  }
  return <Run key={`${mode}-${seed}`} mode={mode} seed={seed} setMode={setMode} setSeed={setSeed} />;
}

function Run({ mode, seed, setMode, setSeed }) {
  const { isLoggedIn } = useAuth();
  const [puz, setPuz] = useState(null);
  const [picked, setPicked] = useState([]);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");

  useEffect(() => {
    let off = false;
    (async () => {
      try {
        const p = await arcadeReq("GET", "/chem/puzzle", { params: { mode, seed: mode === "practice" ? seed : undefined } });
        if (off) return;
        setPuz(p);
        if (mode === "daily") {
          let prior = playedToday(GAME, p.day)?.detail;
          if (!prior && isLoggedIn) {
            const st = await arcadeReq("GET", "/status", { params: { game: GAME } }).catch(() => null);
            if (st?.played) prior = st.detail;
          }
          if (prior && !off) setRes({ ...prior, already_played: true, share: prior.share, day: p.day });
        }
      } catch (e) { if (!off) setErr(e.message); }
    })();
    return () => { off = true; };
  }, [mode, seed, isLoggedIn]);

  const toggle = (name) => setPicked((cur) => (cur.includes(name) ? cur.filter((n) => n !== name) : cur.length < 5 ? [...cur, name] : cur));

  async function lock() {
    if (picked.length !== 5 || busy) return;
    setBusy(true);
    try {
      const out = await arcadeReq("POST", "/chem/submit", { body: { mode, seed: mode === "practice" ? seed : undefined, day: mode === "daily" ? puz.day : undefined, names: picked } });
      if (mode === "daily") recordDaily(GAME, { day: out.day, score: out.pct, results: [], detail: { ...out } });
      setRes(out);
    } catch (e) { setErr(e.status === 409 ? "A new daily puzzle is available. Reload to play it." : e.message); }
    finally { setBusy(false); }
  }

  async function share() {
    const r = await shareText(res.share);
    setToast(r === "copied" ? "Copied to clipboard" : r === "shared" ? "Shared" : "Could not copy — select the text manually");
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  return (
    <div className="ax">
      <SEO title="Chemistry Puzzle — Daily NBA game" description="Ten players, one best five. Pick the lineup with the most chemistry and see how close you got." path="/basketball/game/chemistry" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games</p>
          <h1>Chemistry Puzzle</h1>
          <p className="ax-sub">Ten players. Pick the five with the best archetype fit — scored by the site's lineup engine.</p>
        </div>
        <div className="ax-tabs" role="group" aria-label="Mode">
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>Daily</button>
          <button type="button" aria-pressed={mode === "practice"} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>Practice</button>
          <button type="button" aria-pressed={false} onClick={() => setMode("multi")}>Multiplayer</button>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}

      {puz && !res && (
        <>
          <div className="ax-bar"><span>{puz.season} season</span><span>{picked.length}/5 picked</span></div>
          <div className="ch-layout">
            <div className="ch-grid" role="group" aria-label="Choose five players">
              {puz.players.map((p) => {
                const on = picked.includes(p.name);
                return (
                  <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} selected={on} onClick={() => toggle(p.name)} />
                );
              })}
            </div>
            <aside className="ch-panel" aria-label="Your five">
              <p className="ax-eyebrow">Your five</p>
              <ol className="ch-picks">
                {Array.from({ length: 5 }, (_, i) => {
                  const p = puz.players.find((x) => x.name === picked[i]);
                  return p
                    ? <li key={i} className="on"><button type="button" onClick={() => toggle(p.name)} aria-label={`Remove ${p.name}`}><strong>{p.name}</strong><span className="ax-note">{p.pos} · {p.arch}</span><i aria-hidden="true">×</i></button></li>
                    : <li key={i} className="empty"><span>Pick a player</span></li>;
                })}
              </ol>
              <p className="ax-note" aria-live="polite">
                {picked.length === 0 ? "Tap cards to build your lineup." : `${new Set(picked.map((n) => puz.players.find((x) => x.name === n)?.arch)).size} archetypes · ${new Set(picked.map((n) => puz.players.find((x) => x.name === n)?.pos)).size} positions`}
              </p>
              <div className="ax-actions">
                <button type="button" className="ax-btn" disabled={picked.length !== 5 || busy} onClick={lock}>
                  {busy ? "Scoring…" : mode === "daily" ? "Lock in (one try)" : "Lock in"}
                </button>
                {picked.length > 0 && <button type="button" className="ax-btn ghost" onClick={() => setPicked([])}>Clear</button>}
              </div>
              <p className="ax-note">Scored by the site's lineup engine: archetype fit, spacing and role balance — not just talent.</p>
            </aside>
          </div>
        </>
      )}

      {res && (
        <div className="ax-result">
          <p className="ax-eyebrow">{res.already_played ? "You already played today" : mode === "daily" ? "Daily result" : "Result"}</p>
          <div className="ax-score">{Math.round(res.pct)}%</div>
          <p className="ax-note">out of 100 (worst possible five = 0, best = 100) · {res.is_best ? "you found the best five 🧪" : `your five ranks ${res.rank} of ${res.of}`}</p>
          {res.rank_board && <p className="ax-note">Board rank {res.rank_board.place} of {res.rank_board.of}</p>}
          {!res.saved && !isLoggedIn && !res.already_played && <p className="ax-note">Sign in to put your score on the leaderboard.</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">🔥 {g.streak}-day streak</p>}
          <div className="ch-fives">
            <Five title="Your five" five={res.mine} />
            <Five title="Best five" five={res.best} accent />
          </div>
          <div className="ch-compare">
            <div>
              <Pairs title="Your best fits" pairs={res.mine.notes.fits} kind="fit" />
              <Pairs title="Where yours clash" pairs={res.mine.notes.clashes} kind="clash" />
            </div>
            <div>
              <Pairs title="Best five's fits" pairs={res.best.notes.fits} kind="fit" />
              <Pairs title="Best five's weakest pairs" pairs={res.best.notes.clashes} kind="clash" />
            </div>
          </div>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>Share</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? "Practice" : "New puzzle"}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          {puz && <Leaderboard game={GAME} day={puz.day} mode={mode} unit="%" />}
        </div>
      )}
    </div>
  );
}
