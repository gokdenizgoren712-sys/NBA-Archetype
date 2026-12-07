import { useCallback, useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useAuth } from "../../contexts/AuthContext";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import {
  arcadeReq, hlEndlessShareText, hlShareText, newSeed, playedToday, readGame, recordDaily, shareText,
} from "../../lib/arcade";
import "./arcade.css";

const GAME = "higher-lower";
const REVEAL_MS = 1200;

function Card({ c, value, unit, state, onPick, label, entering }) {
  const interactive = !!onPick;
  return (
    <div className={`hl-card${interactive ? " pick" : ""}${state ? ` ${state}` : ""}${entering ? " in" : ""}`}
      role={interactive ? "button" : undefined} tabIndex={interactive ? 0 : undefined} aria-label={interactive ? `${label}: ${c.name} ${c.season}` : undefined}
      onClick={onPick} onKeyDown={(e) => interactive && (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onPick())}>
      <div className="hl-name">{c.name}</div>
      <div className="hl-meta">{c.season} · {c.team}</div>
      <span className="hl-badge" style={{ background: ARCHETYPE_COLOR[c.arch] || "#888" }}>{c.arch}</span>
      <div className="hl-val" aria-live="polite">{value ?? "?"}{value != null && unit ? <small>{unit}</small> : null}</div>
    </div>
  );
}

function Leaderboard({ day, mode }) {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    let off = false;
    arcadeReq("GET", "/leaderboard", { params: { game: GAME, mode, day: mode === "daily" ? day : undefined, limit: 10 } })
      .then((r) => !off && setRows(r.entries)).catch(() => !off && setRows([]));
    return () => { off = true; };
  }, [day, mode]);
  if (!rows?.length) return <p className="ax-note">{rows ? "No scores yet — sign in to get on the board." : "Loading board…"}</p>;
  return (
    <table className="ax-board">
      <caption className="ax-eyebrow" style={{ textAlign: "left", marginTop: 18 }}>{mode === "daily" ? "Today" : "All-time best streaks"}</caption>
      <thead><tr><th>#</th><th>Player</th><th>Score</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.rank}><td>{r.rank}</td><td>{r.username}</td><td>{r.score}</td></tr>)}</tbody>
    </table>
  );
}

// Mod/tohum değişince Run `key` ile sıfırdan kurulur: durum sıfırlama efekt içinde setState gerektirmez.
export default function HigherLower() {
  const [mode, setMode] = useState("daily");
  const [seed, setSeed] = useState(() => newSeed());
  return <Run key={`${mode}-${seed}`} mode={mode} seed={seed} setMode={setMode} setSeed={setSeed} />;
}

function Run({ mode, seed, setMode, setSeed }) {
  const { isLoggedIn } = useAuth();
  const [day, setDay] = useState(null);
  const [total, setTotal] = useState(10);
  const [round, setRound] = useState(null);
  const [i, setI] = useState(0);
  const [picks, setPicks] = useState([]);
  const [results, setResults] = useState([]);
  const [reveal, setReveal] = useState(null);       // {pick, correct, answer, left_value, right_value, unit}
  const [done, setDone] = useState(null);           // sunucu /runs yanıtı
  const [err, setErr] = useState(null);
  const [toast, setToast] = useState("");
  const [enter, setEnter] = useState(false);
  const busy = useRef(false);

  const params = useCallback((idx) => ({ mode, i: idx, day: mode === "daily" ? day || undefined : undefined, seed: mode === "endless" ? seed : undefined }), [mode, day, seed]);

  const finish = useCallback(async (finalPicks, finalResults) => {
    try {
      const out = await arcadeReq("POST", "/runs", { body: { game: GAME, mode, seed: mode === "endless" ? seed : undefined, day: mode === "daily" ? day : undefined, picks: finalPicks } });
      if (mode === "daily") recordDaily(GAME, { day: out.day, score: out.score, results: out.results });
      setDone(out);
    } catch (e) {
      // Sunucu kaydı başarısızsa yerel sonucu yine göster (günlükte kaydetmeyi yazmayız).
      setDone({ score: finalResults.filter(Boolean).length, results: finalResults, mode, day, offline: true, error: e.message });
    }
  }, [mode, seed, day]);

  // Mod / tohum değişince baştan başla.
  useEffect(() => {
    let off = false;
    (async () => {
      try {
        const first = await arcadeReq("GET", "/hl/round", { params: { mode, i: 0, seed: mode === "endless" ? seed : undefined } });
        if (off) return;
        setDay(first.day); setTotal(first.total || 0);
        if (mode === "daily") {
          const local = playedToday(GAME, first.day);
          let prior = local && { score: local.score, results: local.results, day: first.day };
          if (!prior && isLoggedIn) {
            const st = await arcadeReq("GET", "/status", { params: { game: GAME } }).catch(() => null);
            if (st?.played) prior = { score: st.score, results: st.results, day: st.day };
          }
          if (prior && !off) { setDone({ ...prior, mode: "daily", already_played: true }); return; }
        }
        setRound(first);
      } catch (e) { if (!off) setErr(e.message); }
    })();
    return () => { off = true; };
  }, [mode, seed, isLoggedIn]);

  async function pick(side) {
    if (busy.current || reveal || !round) return;
    busy.current = true;
    try {
      const a = await arcadeReq("POST", "/hl/answer", { body: { mode, seed: mode === "endless" ? seed : undefined, day: mode === "daily" ? day : undefined, i, pick: side } });
      const np = [...picks, side], nr = [...results, a.correct];
      setPicks(np); setResults(nr); setReveal({ ...a, pick: side });
      const over = mode === "endless" ? !a.correct : i + 1 >= total;
      await new Promise((r) => setTimeout(r, REVEAL_MS));
      if (over) { setReveal(null); await finish(np, nr); return; }
      const nxt = await arcadeReq("GET", "/hl/round", { params: params(i + 1) });
      setReveal(null); setEnter(true); setRound(nxt); setI(i + 1);
    } catch (e) {
      setErr(e.status === 409 ? "A new daily puzzle is available. Reload to play it." : e.message);
    } finally { busy.current = false; }
  }

  function again() { setSeed(newSeed()); setMode("endless"); }
  async function share() {
    const text = done.mode === "endless" ? hlEndlessShareText(done.score) : hlShareText(done.score, done.results.length || total, done.results);
    const r = await shareText(text);
    setToast(r === "copied" ? "Copied to clipboard" : r === "shared" ? "Shared" : "Could not copy — select the text manually");
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  const streak = mode === "endless" ? results.filter(Boolean).length : null;
  const stateOf = (side) => (reveal ? (reveal.answer === side ? "ok" : reveal.pick === side ? "bad" : "") : "");

  return (
    <div className="ax">
      <SEO title="Higher / Lower — Daily NBA game" description="Two player-seasons, one question. Who had more? A daily 10-round puzzle plus endless streak mode." path="/basketball/game/higher-lower" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games</p>
          <h1>Higher / Lower</h1>
          <p className="ax-sub">Two player-seasons, one question. Pick the card you think is higher.</p>
        </div>
        <div className="ax-tabs" role="group" aria-label="Mode">
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>Daily</button>
          <button type="button" aria-pressed={mode === "endless"} onClick={() => { setSeed(newSeed()); setMode("endless"); }}>Endless</button>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}

      {!done && round && (
        <>
          <div className="ax-bar">
            {mode === "daily"
              ? <div className="ax-dots" aria-label={`Round ${i + 1} of ${total}`}>{Array.from({ length: total }, (_, k) => <span key={k} className={`ax-dot ${k < results.length ? (results[k] ? "ok" : "bad") : k === i ? "now" : ""}`} />)}</div>
              : <span>Streak <strong>{streak}</strong></span>}
            <span>{mode === "daily" ? `${results.filter(Boolean).length}/${total}` : `Best ${g.best || 0}`}</span>
          </div>
          <div className="ax-q" role="heading" aria-level={2}>{round.question.text}</div>
          <div className="ax-duel">
            <Card c={round.left} label="Pick left" onPick={reveal ? undefined : () => pick("left")} state={stateOf("left")}
              value={reveal?.left_value} unit={reveal?.unit} />
            <Card key={`${i}-${round.right.name}-${round.right.season}`} c={round.right} label="Pick right" entering={enter}
              onPick={reveal ? undefined : () => pick("right")} state={stateOf("right")} value={reveal?.right_value} unit={reveal?.unit} />
          </div>
          <p className="hl-hint">{reveal ? (reveal.correct ? "Correct!" : "Not this time.") : "Tap the card with the higher value."}</p>
        </>
      )}

      {done && (
        <div className="ax-result">
          <p className="ax-eyebrow">{done.already_played ? "You already played today" : mode === "daily" ? "Daily result" : "Run over"}</p>
          <div className="ax-score">{mode === "daily" ? `${done.score}/${done.results?.length || total}` : done.score}</div>
          {mode === "daily" && <div className="ax-grid" aria-label="Round results">{(done.results || []).map((r) => (r ? "🟩" : "🟥")).join("")}</div>}
          {mode === "endless" && <p className="ax-note">{done.score === 1 ? "1 in a row" : `${done.score} in a row`}</p>}
          {done.rank && <p className="ax-note">Rank {done.rank.place} of {done.rank.of}</p>}
          {!done.saved && !isLoggedIn && !done.already_played && <p className="ax-note">Sign in to put your score on the leaderboard.</p>}
          {done.error && <p className="ax-note" role="alert">Could not save your score: {done.error}</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">🔥 {g.streak}-day streak</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>Share</button>
            <button type="button" className="ax-btn ghost" onClick={again}>{mode === "daily" ? "Practice (endless)" : "Play again"}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          {day && <Leaderboard day={day} mode={mode} />}
        </div>
      )}
    </div>
  );
}
