import { useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import PlayerCard from "../../components/PlayerCard";
import { arcadeReq } from "../../lib/arcade";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/daily-player";
const COLS = [["arch", "Archetype"], ["mod", "Modifier"], ["era", "Era"], ["team", "Team"], ["pos", "Pos"], ["height", "Height"], ["peak", "Peak"]];
const SHORT = { Archetype: "Arch", Modifier: "Mod" };
const ARROW = { up: "↑", down: "↓" };
const SQ = { green: "🟩", yellow: "🟨", gray: "⬛", na: "⬜" };

/** Daily Player Duel (M3) — herkes aynı gizli oyuncuyu arar. Rakiplerin tahmini yalnız renk ızgarası olarak gelir. */
export default function DPDuel({ tabs }) {
  return (
    <div className="ax dp">
      <SEO title="Daily Player Duel — multiplayer NBA game" description="Race friends to find the same hidden NBA player. Fewer guesses and a faster solve win." path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games · multiplayer</p>
          <h1>Daily Player Duel</h1>
          <p className="ax-sub">2–4 players hunt the same hidden player, eight guesses each. You only see the colors of your rivals' guesses.</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="daily-duel" title="Daily Player Duel" path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

function Cell({ c, label }) {
  const hint = c.state === "na" ? "no data" : c.dir === "up" ? "answer is higher" : c.dir === "down" ? "answer is lower" : "";
  return (
    <div className={`dp-cell ${c.state}`} role="cell" aria-label={`${label}: ${c.value}${hint ? `, ${hint}` : ""}, ${c.state}`}>
      <i className="dp-lab" aria-hidden="true">{SHORT[label] || label}</i>
      <span>{c.value}{c.dir && <b aria-hidden="true"> {ARROW[c.dir]}</b>}</span>
    </div>
  );
}

function Board({ room, send, msLeft }) {
  const g = room.game_view;
  const names = Object.fromEntries(room.players.map((p) => [p.pid, p.name]));
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState([]);
  const [hi, setHi] = useState(-1);
  const [err, setErr] = useState("");
  const inputRef = useRef(null);
  const secs = msLeft == null ? null : Math.ceil(msLeft / 1000);
  const finished = g.over;
  const done = g.solved || g.me.length >= g.max;
  const prevN = useRef(g.me.length);

  useEffect(() => {
    if (q.trim().length < 1) return undefined;
    let off = false;
    const t = setTimeout(() => { arcadeReq("GET", "/daily/players", { params: { q } }).then((r) => { if (!off) { setOpts(r.players.map((p) => p.name)); setHi(-1); } }).catch(() => {}); }, 150);
    return () => { off = true; clearTimeout(t); };
  }, [q]);
  useEffect(() => { if (g.me.length !== prevN.current) { prevN.current = g.me.length; setQ(""); setOpts([]); setErr(""); inputRef.current?.focus(); } }, [g.me.length]);

  const shown = q.trim().length >= 1 ? opts.filter((n) => !g.me.some((r) => r.guess.name === n)) : [];
  const submit = (name) => { const n = (name || q).trim(); if (n && !done && !finished) { setErr(""); send({ t: "action", a: "guess", name: n }); } };
  const onKey = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => Math.min(h + 1, shown.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); submit(shown[hi] || q); }
    else if (e.key === "Escape") setOpts([]);
  };
  const rivals = room.players.filter((p) => p.pid !== room.you);

  return (
    <section aria-label="Duel board">
      <div className="ax-bar" aria-live="polite">
        <span>{finished ? "Duel over" : done ? (g.solved ? "Solved — waiting for the others…" : "Out of guesses — waiting…") : `${g.max - g.me.length} guesses left`}</span>
        <span>{!finished && secs != null ? `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}` : ""}</span>
      </div>

      {!finished && !done && (
        <div className="dp-input">
          <div className="dp-combo">
          <input ref={inputRef} className="dp-field" value={q} placeholder="Type a player name…" aria-label="Player name" role="combobox"
            aria-expanded={shown.length > 0} aria-controls="dpd-list" aria-autocomplete="list" autoComplete="off" autoCapitalize="off"
            onChange={(e) => setQ(e.target.value)} onKeyDown={onKey} />
          {shown.length > 0 && (
            <ul id="dpd-list" className="dp-list" role="listbox">
              {shown.map((n, i) => <li key={n} role="option" aria-selected={i === hi} className={i === hi ? "on" : ""} onMouseDown={(e) => { e.preventDefault(); submit(n); }}>{n}</li>)}
            </ul>
          )}
          </div>
          <button type="button" className="ax-btn" disabled={!q.trim()} onClick={() => submit()}>Guess</button>
        </div>
      )}
      {err && <p className="ax-note" role="alert">{err}</p>}

      {g.me.length > 0 && (
        <div className="dp-board" role="table" aria-label="Your guesses">
          <div className="dp-row dp-head" role="row"><div role="columnheader">Player</div>{COLS.map(([k, l]) => <div key={k} role="columnheader">{l}</div>)}</div>
          {g.me.map((r, i) => (
            <div key={`${r.guess.name}-${i}`} className="dp-row" role="row">
              <div className="dp-name" role="rowheader">{r.guess.name}<small>{r.guess.season}</small></div>
              {COLS.map(([k, l]) => <Cell key={k} c={r.cells[k]} label={l} />)}
            </div>
          ))}
        </div>
      )}
      {!finished && !done && <div className="dp-mystery"><PlayerCard size="sm" interactive={false} hidden player={{}} /><p className="hl-hint">Who is this player-season?</p></div>}

      <ol className="hr-board du-rivals" aria-label="Scoreboard">
        {room.players.map((p) => {
          const o = g.others[p.pid];
          const win = g.winner?.includes(p.pid);
          return (
            <li key={p.pid} className={win ? "win" : ""}>
              <strong>{win ? "👑 " : ""}{names[p.pid]}{p.pid === room.you ? " (you)" : ""}<ConnPill player={p} /></strong>
              <span className="du-grid" aria-label={p.pid === room.you ? "Your guesses" : `${names[p.pid]}'s guess colors`}>
                {(p.pid === room.you ? g.me.map((r) => COLS.map(([k]) => r.cells[k].state)) : o?.grid || []).map((row, i) => <span key={i}>{row.map((s) => SQ[s]).join("")}</span>)}
              </span>
              <span className="hr-pts">{g.scores[p.pid] || 0}</span>
            </li>
          );
        })}
      </ol>
      {rivals.length > 0 && !finished && <p className="hl-hint">🟩 match · 🟨 close · ⬛ no · ⬜ no data</p>}

      {finished && g.answer && (
        <div className="ax-result">
          <p className="ax-eyebrow">{g.winner?.length ? `${g.winner.map((w) => names[w]).join(" & ")} won` : "Nobody found the player"}</p>
          {g.answer.card && <div className="dp-reveal"><PlayerCard size="lg" interactive={false} player={g.answer.card} season={g.answer.season} /></div>}
          <p className="ax-note">The player was <strong>{g.answer.name}</strong> — {g.answer.season} peak · {g.answer.arch}{g.answer.mod ? ` · ${g.answer.mod}` : ""}</p>
        </div>
      )}
    </section>
  );
}
