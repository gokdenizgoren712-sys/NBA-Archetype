import { useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { CrownIcon } from "../../game/GameIcons";
import PlayerCard from "../../components/PlayerCard";
import { rich } from "../../i18n/rich";
import { arcadeReq } from "../../lib/arcade";
import RoomLobby from "./RoomLobby";
import ConnPill from "./ConnPill";
import "./arcade.css";

const PATH = "/basketball/game/daily-player";
const COLS = ["arch", "mod", "era", "team", "pos", "height", "peak"];
const ARROW = { up: "↑", down: "↓" };
const SQ = { green: "🟩", yellow: "🟨", gray: "⬛", na: "⬜" };

/** Daily Player Duel (M3) — herkes aynı gizli oyuncuyu arar. Rakiplerin tahmini yalnız renk ızgarası olarak gelir. */
export default function DPDuel({ tabs }) {
  const { t } = useLang();
  return (
    <div className="ax dp">
      <SEO title={t("gm.du.seo_title")} description={t("gm.du.seo_desc")} path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.race.eyebrow")}</p>
          <h1>{t("gm.du.h1")}</h1>
          <p className="ax-sub">{t("gm.du.sub")}</p>
        </div>
        {tabs}
      </div>
      <RoomLobby game="daily-duel" title={t("gm.du.h1")} path={PATH}>
        {({ room, send, msLeft }) => <Board room={room} send={send} msLeft={msLeft} />}
      </RoomLobby>
    </div>
  );
}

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

function Board({ room, send, msLeft }) {
  const { t, tp } = useLang();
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
    const tm = setTimeout(() => { arcadeReq("GET", "/daily/players", { params: { q } }).then((r) => { if (!off) { setOpts(r.players.map((p) => p.name)); setHi(-1); } }).catch(() => {}); }, 150);
    return () => { off = true; clearTimeout(tm); };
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
    <section aria-label={t("gm.du.board")}>
      <div className="ax-bar" aria-live="polite">
        <span>{finished ? t("gm.du.over") : done ? (g.solved ? t("gm.du.solved_wait") : t("gm.du.out_wait")) : tp("gm.dp.left", g.max - g.me.length)}</span>
        <span>{!finished && secs != null ? `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}` : ""}</span>
      </div>

      {!finished && !done && (
        <div className="dp-input">
          <div className="dp-combo">
          <input ref={inputRef} className="dp-field" value={q} placeholder={t("gm.dp.ph")} aria-label={t("gm.dp.player_aria")} role="combobox"
            aria-expanded={shown.length > 0} aria-controls="dpd-list" aria-autocomplete="list" autoComplete="off" autoCapitalize="off"
            onChange={(e) => setQ(e.target.value)} onKeyDown={onKey} />
          {shown.length > 0 && (
            <ul id="dpd-list" className="dp-list" role="listbox">
              {shown.map((n, i) => <li key={n} role="option" aria-selected={i === hi} className={i === hi ? "on" : ""} onMouseDown={(e) => { e.preventDefault(); submit(n); }}>{n}</li>)}
            </ul>
          )}
          </div>
          <button type="button" className="ax-btn" disabled={!q.trim()} onClick={() => submit()}>{t("gm.dp.guess")}</button>
        </div>
      )}
      {err && <p className="ax-note" role="alert">{err}</p>}

      {g.me.length > 0 && (
        <div className="dp-board" role="table" aria-label={t("gm.dp.your_guesses")}>
          <div className="dp-row dp-head" role="row"><div role="columnheader">{t("gm.dp.player")}</div>{COLS.map((k) => <div key={k} role="columnheader">{t(`gm.dp.col.${k}`)}</div>)}</div>
          {g.me.map((r, i) => (
            <div key={`${r.guess.name}-${i}`} className="dp-row" role="row">
              <div className="dp-name" role="rowheader">{r.guess.name}<small>{r.guess.season}</small></div>
              {COLS.map((k) => <Cell key={k} c={r.cells[k]} k={k} />)}
            </div>
          ))}
        </div>
      )}
      {!finished && !done && <div className="dp-mystery"><PlayerCard size="sm" interactive={false} hidden player={{}} /><p className="hl-hint">{t("gm.dp.who")}</p></div>}

      <ol className="hr-board du-rivals" aria-label={t("gm.race.scoreboard")}>
        {room.players.map((p) => {
          const o = g.others[p.pid];
          const win = g.winner?.includes(p.pid);
          return (
            <li key={p.pid} className={win ? "win" : ""}>
              <strong>{win ? <><CrownIcon size={14} /> </> : null}{names[p.pid]}{p.pid === room.you ? t("gm.race.you") : ""}<ConnPill player={p} /></strong>
              <span className="du-grid" aria-label={p.pid === room.you ? t("gm.dp.your_guesses") : t("gm.du.rival_aria", { name: names[p.pid] })}>
                {(p.pid === room.you ? g.me.map((r) => COLS.map(([k]) => r.cells[k].state)) : o?.grid || []).map((row, i) => <span key={i}>{row.map((s) => SQ[s]).join("")}</span>)}
              </span>
              <span className="hr-pts">{g.scores[p.pid] || 0}</span>
            </li>
          );
        })}
      </ol>
      {rivals.length > 0 && !finished && <p className="hl-hint">{t("gm.dp.legend_duel")}</p>}

      {finished && g.answer && (
        <div className="ax-result">
          <p className="ax-eyebrow">{g.winner?.length ? t("gm.du.won", { names: g.winner.map((w) => names[w]).join(" & ") }) : t("gm.du.nobody")}</p>
          {g.answer.card && <div className="dp-reveal"><PlayerCard size="lg" interactive={false} player={g.answer.card} season={g.answer.season} /></div>}
          <p className="ax-note">{rich(t("gm.dp.was", { season: g.answer.season, arch: g.answer.arch, mod: g.answer.mod ? ` · ${g.answer.mod}` : "" }), { name: <strong>{g.answer.name}</strong> })}</p>
        </div>
      )}
    </section>
  );
}
