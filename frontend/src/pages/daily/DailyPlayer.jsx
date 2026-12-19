import { useEffect, useRef, useState } from "react";
import PlayerCard from "../../components/PlayerCard";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { useAuth } from "../../contexts/AuthContext";
import { rich } from "../../i18n/rich";
import { arcadeReq, newSeed, playedToday, readGame, recordDaily, shareText } from "../../lib/arcade";
import { codeFromSearch } from "../../lib/rooms";
import DPDuel from "./DPDuel";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAME = "daily-player";
const MAX = 8;
const COLS = ["arch", "mod", "era", "team", "pos", "height", "peak"];
const ARROW = { up: "↑", down: "↓" };

function Cell({ c, k }) {
  const { t } = useLang();
  const hint = c.state === "na" ? t("gm.dp.nodata") : c.dir === "up" ? t("gm.dp.higher") : c.dir === "down" ? t("gm.dp.lower") : "";
  return (
    <div className={`dp-cell ${c.state}`} role="cell" aria-label={t("gm.dp.cell_aria", { label: t(`gm.dp.col.${k}`), value: c.value, hint: hint ? `, ${hint}` : "", state: t(`gm.dp.st.${c.state}`) })}>
      <i className="dp-lab" aria-hidden="true">{k === "arch" || k === "mod" ? t(`gm.dp.short.${k}`) : t(`gm.dp.col.${k}`)}</i>
      <span>{c.value}{c.dir && <b aria-hidden="true"> {ARROW[c.dir]}</b>}</span>
    </div>
  );
}

function Row({ g }) {
  return (
    <div className="dp-row" role="row">
      <div className="dp-name" role="rowheader">{g.guess.name}<small>{g.guess.season}</small></div>
      {COLS.map((k) => <Cell key={k} c={g.cells[k]} k={k} />)}
    </div>
  );
}

export default function DailyPlayer() {
  const { t } = useLang();
  // Davet bağlantısı (?room=KOD) doğrudan Duel sekmesini açar.
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "duel" : "daily"));
  const [seed, setSeed] = useState(() => newSeed());
  if (mode === "duel") {
    return <DPDuel tabs={(
      <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
        <button type="button" aria-pressed={false} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
        <button type="button" aria-pressed={false} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.dp.mode.practice")}</button>
        <button type="button" aria-pressed onClick={() => setMode("duel")}>{t("gm.dp.mode.duel")}</button>
      </div>
    )} />;
  }
  return <Run key={`${mode}-${seed}`} mode={mode} seed={seed} setMode={setMode} setSeed={setSeed} />;
}

function Run({ mode, seed, setMode, setSeed }) {
  const { isLoggedIn } = useAuth();
  const { t, tp } = useLang();
  const [game, setGame] = useState(null);           // {token, day}
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState([]);
  const [hi, setHi] = useState(-1);
  const [done, setDone] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");
  const inputRef = useRef(null);

  useEffect(() => {
    let off = false;
    (async () => {
      try {
        const s = await arcadeReq("GET", "/daily/start", { params: { mode, seed: mode === "practice" ? seed : undefined } });
        if (off) return;
        setGame(s);
        if (mode === "daily") {
          let prior = playedToday(GAME, s.day)?.detail;
          if (!prior && isLoggedIn) {
            const st = await arcadeReq("GET", "/status", { params: { game: GAME } }).catch(() => null);
            if (st?.played) prior = st.detail;
          }
          if (prior && !off) { setRows(prior.rows.map((cells, i) => ({ guess: { name: prior.guesses?.[i] || "", season: "" }, cells }))); setDone({ ...prior, already_played: true }); }
        }
      } catch (e) { if (!off) setErr(e.message); }
    })();
    return () => { off = true; };
  }, [mode, seed, isLoggedIn]);

  // Otomatik tamamlama (150 ms debounce).
  useEffect(() => {
    if (q.trim().length < 1) return undefined;
    let off = false;
    const tm = setTimeout(() => {
      arcadeReq("GET", "/daily/players", { params: { q } }).then((r) => { if (!off) { setOpts(r.players.map((p) => p.name)); setHi(-1); } }).catch(() => {});
    }, 150);
    return () => { off = true; clearTimeout(tm); };
  }, [q]);

  const shown = q.trim().length >= 1 ? opts.filter((n) => !rows.some((r) => r.guess.name === n)) : [];

  async function submit(name) {
    const pick = (name || q).trim();
    if (!pick || busy || done || !game) return;
    setBusy(true); setErr(null);
    try {
      const r = await arcadeReq("POST", "/daily/guess", { body: { mode, seed: mode === "practice" ? seed : undefined, day: mode === "daily" ? game.day : undefined, name: pick, token: game.token } });
      setRows((cur) => [...cur, { guess: r.guess, cells: r.cells }]);
      setGame((g) => ({ ...g, token: r.token }));
      setQ(""); setOpts([]);
      if (r.done) {
        setDone(r);
        if (mode === "daily") recordDaily(GAME, { day: r.day, score: r.points, results: [], detail: { solved: r.solved, n: r.n, points: r.points, answer: r.answer, rows: r.rows, guesses: [...rows.map((x) => x.guess.name), r.guess.name], share: r.share } });
      } else inputRef.current?.focus();
    } catch (e) { setErr(e.status === 409 ? `${e.message}` : e.message); }
    finally { setBusy(false); }
  }

  function onKey(e) {
    if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => Math.min(h + 1, shown.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); submit(shown[hi] || q); }
    else if (e.key === "Escape") setOpts([]);
  }

  async function share() {
    const r = await shareText(done.share);
    setToast(r === "copied" ? t("gm.copied") : r === "shared" ? t("gm.shared") : t("gm.copy_fail"));
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  const left = MAX - rows.length;
  return (
    <div className="ax dp">
      <SEO title={t("gm.dp.seo_title")} description={t("gm.dp.seo_desc")} path="/basketball/game/daily-player" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.eyebrow.daily")}</p>
          <h1>{t("gm.dp.h1")}</h1>
          <p className="ax-sub">{t("gm.dp.sub", { n: MAX })}</p>
        </div>
        <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
          <button type="button" aria-pressed={mode === "practice"} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.dp.mode.practice")}</button>
          <button type="button" aria-pressed={false} onClick={() => setMode("duel")}>{t("gm.dp.mode.duel")}</button>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}

      {!done && game && (
        <div className="dp-input">
          <div className="ax-bar"><span>{tp("gm.dp.left", left)}</span><span>{rows.length}/{MAX}</span></div>
          <div className="dp-combo">
          <input ref={inputRef} className="dp-field" value={q} placeholder={t("gm.dp.ph")} aria-label={t("gm.dp.player_aria")} role="combobox"
            aria-expanded={shown.length > 0} aria-controls="dp-list" aria-autocomplete="list" autoComplete="off" autoCapitalize="off"
            onChange={(e) => setQ(e.target.value)} onKeyDown={onKey} disabled={busy} />
          {shown.length > 0 && (
            <ul id="dp-list" className="dp-list" role="listbox">
              {shown.map((n, i) => <li key={n} role="option" aria-selected={i === hi} className={i === hi ? "on" : ""} onMouseDown={(e) => { e.preventDefault(); submit(n); }}>{n}</li>)}
            </ul>
          )}
          </div>
          <button type="button" className="ax-btn" disabled={busy || !q.trim()} onClick={() => submit()}>{busy ? "…" : t("gm.dp.guess")}</button>
        </div>
      )}

      {rows.length > 0 && (
        <div className="dp-board" role="table" aria-label={t("gm.dp.your_guesses")}>
          <div className="dp-row dp-head" role="row"><div role="columnheader">{t("gm.dp.player")}</div>{COLS.map((k) => <div key={k} role="columnheader">{t(`gm.dp.col.${k}`)}</div>)}</div>
          {rows.map((r, i) => <Row key={`${r.guess.name}-${i}`} g={r} />)}
        </div>
      )}
      {!done && game && (
        <div className="dp-mystery">
          <div><PlayerCard size="sm" interactive={false} hidden player={{}} /><p className="hl-hint">{t("gm.dp.who")}</p></div>
          <ul className="dp-howto" aria-label={t("gm.dp.howto")}>
            <li><b>{t("gm.dp.h.archmod")}</b>{t("gm.dp.h.archmod_d")}</li>
            <li><b>{t("gm.dp.h.era")}</b>{t("gm.dp.h.era_d")}</li>
            <li><b>{t("gm.dp.h.teampos")}</b>{t("gm.dp.h.teampos_d")}</li>
            <li><b>{t("gm.dp.h.hp")}</b>{t("gm.dp.h.hp_d")}</li>
          </ul>
        </div>
      )}
      {rows.length > 0 && <p className="hl-hint">{t("gm.dp.legend")}</p>}

      {done && (
        <div className="ax-result">
          <p className="ax-eyebrow">{done.already_played ? t("gm.res.already") : done.solved ? t("gm.dp.solved") : t("gm.dp.out")}</p>
          <div className="ax-score">{done.solved ? `${done.n}/${MAX}` : `X/${MAX}`}</div>
          {done.answer.card && <div className="dp-reveal"><PlayerCard size="lg" interactive={false} player={done.answer.card} season={done.answer.season} /></div>}
          <p className="ax-note">{rich(t("gm.dp.was", { season: done.answer.season, arch: done.answer.arch, mod: done.answer.mod ? ` · ${done.answer.mod}` : "" }), { name: <strong>{done.answer.name}</strong> })}</p>
          {done.rank_board && <p className="ax-note">{t("gm.dp.board_rank", { p: done.rank_board.place, n: done.rank_board.of, pts: done.points })}</p>}
          {!done.saved && !isLoggedIn && !done.already_played && <p className="ax-note">{t("gm.res.signin")}</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">{t("gm.res.streak", { n: g.streak })}</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>{t("gm.share")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? t("gm.dp.mode.practice") : t("gm.dp.new_player")}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          {game && <Leaderboard game={GAME} day={game.day} mode={mode} unit=" pts" />}
        </div>
      )}
    </div>
  );
}
