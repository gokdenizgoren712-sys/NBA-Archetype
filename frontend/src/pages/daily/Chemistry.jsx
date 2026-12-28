import { useEffect, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import PlayerCard from "../../components/PlayerCard";
import { arcadeReq, newSeed, playedToday, readGame, recordDaily, shareText } from "../../lib/arcade";
import { codeFromSearch } from "../../lib/rooms";
import ChemistryDraft from "./ChemistryDraft";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAME = "chemistry";

function Five({ title, five, accent }) {
  const { t } = useLang();
  return (
    <div className={`ch-five${accent ? " best" : ""}`}>
      <p className="ax-eyebrow">{t("gm.ch.five_head", { title, n: five.archetypes })}</p>
      <div className="ch-row">
        {five.players.map((p) => <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} />)}
      </div>
      <p className="ax-note">{t("gm.ch.lineup_score", { n: Math.round(five.score * 100) })}</p>
    </div>
  );
}

function Pairs({ title, pairs, kind }) {
  const { t } = useLang();
  return (
    <div className={`ch-pairs ${kind}`}>
      <p className="ax-eyebrow">{title}</p>
      {pairs.map((p) => (
        <p key={`${p.a}-${p.b}`} className="ch-pair">
          <strong>{p.a}</strong> + <strong>{p.b}</strong>
          <span className="ax-note"> {t("gm.ch.fit", { a: p.archs[0], b: p.archs[1], n: Math.round(p.fit * 100) })}</span>
        </p>
      ))}
    </div>
  );
}

export default function Chemistry() {
  const { t } = useLang();
  // Davet bağlantısı (?room=KOD) doğrudan Multiplayer sekmesini açar.
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "multi" : "daily"));
  const [seed, setSeed] = useState(() => newSeed());
  if (mode === "multi") {
    return <ChemistryDraft tabs={(
      <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
        <button type="button" aria-pressed={false} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
        <button type="button" aria-pressed={false} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.ch.practice")}</button>
        <button type="button" aria-pressed onClick={() => setMode("multi")}>{t("gm.rl.multiplayer")}</button>
      </div>
    )} />;
  }
  return <Run key={`${mode}-${seed}`} mode={mode} seed={seed} setMode={setMode} setSeed={setSeed} />;
}

function Run({ mode, seed, setMode, setSeed }) {
  const { isLoggedIn } = useAuth();
  const { t } = useLang();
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
    } catch (e) { setErr(e.status === 409 ? t("gm.hl.new_daily") : e.message); }
    finally { setBusy(false); }
  }

  async function share() {
    const r = await shareText(res.share);
    setToast(r === "copied" ? t("gm.copied") : r === "shared" ? t("gm.shared") : t("gm.copy_fail"));
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  return (
    <div className="ax">
      <SEO title={t("gm.ch.seo_title")} description={t("gm.ch.seo_desc")} path="/basketball/game/chemistry" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.eyebrow.daily")}</p>
          <h1>{t("gm.ch.h1")}</h1>
          <p className="ax-sub">{t("gm.ch.sub")}</p>
        </div>
        <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
          <button type="button" aria-pressed={mode === "practice"} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.ch.practice")}</button>
          <button type="button" aria-pressed={false} onClick={() => setMode("multi")}>{t("gm.rl.multiplayer")}</button>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}

      {puz && !res && (
        <>
          <div className="ax-bar"><span>{t("gm.ch.season", { s: puz.season })}</span><span>{t("gm.ch.picked", { n: picked.length })}</span></div>
          <div className="ch-layout">
            <div className="ch-grid" role="group" aria-label={t("gm.ch.choose_aria")}>
              {puz.players.map((p) => {
                const on = picked.includes(p.name);
                return (
                  <PlayerCard key={p.name} size="xs" interactive={false} player={p.card} selected={on} onClick={() => toggle(p.name)} />
                );
              })}
            </div>
            <aside className="ch-panel" aria-label={t("gm.ch.your_five_aria")}>
              <p className="ax-eyebrow">{t("gm.ch.your_five")}</p>
              <ol className="ch-picks">
                {Array.from({ length: 5 }, (_, i) => {
                  const p = puz.players.find((x) => x.name === picked[i]);
                  return p
                    ? <li key={i} className="on"><button type="button" onClick={() => toggle(p.name)} aria-label={t("gm.ch.remove", { name: p.name })}><strong>{p.name}</strong><span className="ax-note">{p.pos} · {p.arch}</span><i aria-hidden="true">×</i></button></li>
                    : <li key={i} className="empty"><span>{t("gm.ch.pick_player")}</span></li>;
                })}
              </ol>
              <p className="ax-note" aria-live="polite">
                {picked.length === 0 ? t("gm.ch.tap") : t("gm.ch.counts", { a: new Set(picked.map((n) => puz.players.find((x) => x.name === n)?.arch)).size, b: new Set(picked.map((n) => puz.players.find((x) => x.name === n)?.pos)).size })}
              </p>
              <div className="ax-actions">
                <button type="button" className="ax-btn" disabled={picked.length !== 5 || busy} onClick={lock}>
                  {busy ? t("gm.ch.scoring") : mode === "daily" ? t("gm.ch.lock_daily") : t("gm.ch.lock")}
                </button>
                {picked.length > 0 && <button type="button" className="ax-btn ghost" onClick={() => setPicked([])}>{t("gm.ch.clear")}</button>}
              </div>
              <p className="ax-note">{t("gm.ch.engine")}</p>
            </aside>
          </div>
        </>
      )}

      {res && (
        <div className="ax-result">
          <p className="ax-eyebrow">{res.already_played ? t("gm.res.already") : mode === "daily" ? t("gm.res.daily") : t("gm.ch.result")}</p>
          <div className="ax-score">{Math.round(res.pct)}%</div>
          <p className="ax-note">{t("gm.ch.out_of", { x: res.is_best ? t("gm.ch.found_best") : t("gm.ch.rank", { r: res.rank, n: res.of }) })}</p>
          {res.rank_board && <p className="ax-note">{t("gm.ch.board_rank", { p: res.rank_board.place, n: res.rank_board.of })}</p>}
          {!res.saved && !isLoggedIn && !res.already_played && <p className="ax-note">{t("gm.res.signin")}</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">{t("gm.res.streak", { n: g.streak })}</p>}
          <div className="ch-fives">
            <Five title={t("gm.ch.your_five")} five={res.mine} />
            <Five title={t("gm.ch.best_five")} five={res.best} accent />
          </div>
          <div className="ch-compare">
            <div>
              <Pairs title={t("gm.ch.your_fits")} pairs={res.mine.notes.fits} kind="fit" />
              <Pairs title={t("gm.ch.your_clash")} pairs={res.mine.notes.clashes} kind="clash" />
            </div>
            <div>
              <Pairs title={t("gm.ch.best_fits")} pairs={res.best.notes.fits} kind="fit" />
              <Pairs title={t("gm.ch.best_clash")} pairs={res.best.notes.clashes} kind="clash" />
            </div>
          </div>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>{t("gm.share")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? t("gm.ch.practice") : t("gm.ch.new_puzzle")}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          {puz && <Leaderboard game={GAME} day={puz.day} mode={mode} unit="%" />}
        </div>
      )}
    </div>
  );
}
