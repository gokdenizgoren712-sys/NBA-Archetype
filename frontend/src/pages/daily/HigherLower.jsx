import { useCallback, useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import PlayerCard from "../../components/PlayerCard";
import {
  arcadeReq, hlEndlessShareText, hlShareText, newSeed, playedToday, readGame, recordDaily, shareText,
} from "../../lib/arcade";
import { codeFromSearch } from "../../lib/rooms";
import HLRace from "./HLRace";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAME = "higher-lower";
const REVEAL_MS = 1200;

// Soruyu cevaplatan alan kartta gizli ("?"): API zaten göndermiyor, hidden yalnızca görünümü belirler.
const HIDE = { overall: ["rating"], pts: ["pts"] };

function Slot({ c, qtype, value, unit, state, onPick, entering }) {
  const live = !!onPick;
  return (
    <div className={`hl-slot${state ? ` ${state}` : ""}${entering ? " in" : ""}`}>
      <PlayerCard size="sm" interactive={false} player={c.card} hidden={HIDE[qtype] || false}
        onClick={live ? onPick : undefined} selected={state === "bad" || state === "ok"} />
      <div className="hl-val" aria-live="polite">{value ?? "?"}{value != null && unit ? <small>{unit}</small> : null}</div>
    </div>
  );
}

// Mod/tohum değişince Run `key` ile sıfırdan kurulur: durum sıfırlama efekt içinde setState gerektirmez.
export default function HigherLower() {
  const { t } = useLang();
  // Davet bağlantısı (?room=KOD) doğrudan Multiplayer sekmesini açar.
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "race" : "daily"));
  const [seed, setSeed] = useState(() => newSeed());
  if (mode === "race") {
    return <HLRace tabs={(
      <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
        <button type="button" aria-pressed={false} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
        <button type="button" aria-pressed={false} onClick={() => { setSeed(newSeed()); setMode("endless"); }}>{t("gm.mode.endless")}</button>
        <button type="button" aria-pressed onClick={() => setMode("race")}>{t("gm.mode.race")}</button>
      </div>
    )} />;
  }
  return <Run key={`${mode}-${seed}`} mode={mode} seed={seed} setMode={setMode} setSeed={setSeed} />;
}

function Run({ mode, seed, setMode, setSeed }) {
  const { isLoggedIn } = useAuth();
  const { t, tp } = useLang();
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
      setErr(e.status === 409 ? t("gm.hl.new_daily") : e.message);
    } finally { busy.current = false; }
  }

  function again() { setSeed(newSeed()); setMode("endless"); }
  async function share() {
    const text = done.mode === "endless" ? hlEndlessShareText(done.score, t("gm.hl.share_streak", { n: done.score })) : hlShareText(done.score, done.results.length || total, done.results, t("gm.hl.share_name"));
    const r = await shareText(text);
    setToast(r === "copied" ? t("gm.copied") : r === "shared" ? t("gm.shared") : t("gm.copy_fail"));
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  const streak = mode === "endless" ? results.filter(Boolean).length : null;
  const stateOf = (side) => (reveal ? (reveal.answer === side ? "ok" : reveal.pick === side ? "bad" : "") : "");

  return (
    <div className="ax">
      <SEO title={t("gm.hl.seo_title")} description={t("gm.hl.seo_desc")} path="/basketball/game/higher-lower" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.eyebrow.daily")}</p>
          <h1>{t("gm.hl.h1")}</h1>
          <p className="ax-sub">{t("gm.hl.sub")}</p>
        </div>
        <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
          <button type="button" aria-pressed={mode === "endless"} onClick={() => { setSeed(newSeed()); setMode("endless"); }}>{t("gm.mode.endless")}</button>
          <button type="button" aria-pressed={false} onClick={() => setMode("race")}>{t("gm.mode.race")}</button>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}

      {!done && round && (
        <>
          <div className="ax-bar">
            {mode === "daily"
              ? <div className="ax-dots" aria-label={t("gm.hl.round_aria", { i: i + 1, n: total })}>{Array.from({ length: total }, (_, k) => <span key={k} className={`ax-dot ${k < results.length ? (results[k] ? "ok" : "bad") : k === i ? "now" : ""}`} />)}</div>
              : <span>{t("gm.hl.streak")} <strong>{streak}</strong></span>}
            <span>{mode === "daily" ? `${results.filter(Boolean).length}/${total}` : t("gm.hl.best", { n: g.best || 0 })}</span>
          </div>
          <div className="ax-q" role="heading" aria-level={2}>{round.question.text}</div>
          <div className="ax-duel">
            <Slot c={round.left} qtype={round.question.type} onPick={reveal ? undefined : () => pick("left")} state={stateOf("left")}
              value={reveal?.left_value} unit={reveal?.unit} />
            <Slot key={`${i}-${round.right.name}-${round.right.season}`} c={round.right} qtype={round.question.type} entering={enter}
              onPick={reveal ? undefined : () => pick("right")} state={stateOf("right")} value={reveal?.right_value} unit={reveal?.unit} />
          </div>
          <p className="hl-hint">{reveal ? (reveal.correct ? t("gm.hl.correct") : t("gm.hl.wrong")) : t("gm.hl.tap")}</p>
        </>
      )}

      {done && (
        <div className="ax-result">
          <p className="ax-eyebrow">{done.already_played ? t("gm.res.already") : mode === "daily" ? t("gm.res.daily") : t("gm.res.over")}</p>
          <div className="ax-score">{mode === "daily" ? `${done.score}/${done.results?.length || total}` : done.score}</div>
          {mode === "daily" && <div className="ax-grid" aria-label={t("gm.res.aria")}>{(done.results || []).map((r) => (r ? "🟩" : "🟥")).join("")}</div>}
          {mode === "endless" && <p className="ax-note">{tp("gm.res.in_a_row", done.score)}</p>}
          {done.rank && <p className="ax-note">{t("gm.res.rank", { p: done.rank.place, n: done.rank.of })}</p>}
          {!done.saved && !isLoggedIn && !done.already_played && <p className="ax-note">{t("gm.res.signin")}</p>}
          {done.error && <p className="ax-note" role="alert">{t("gm.res.save_fail", { e: done.error })}</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">{t("gm.res.streak", { n: g.streak })}</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>{t("gm.share")}</button>
            <button type="button" className="ax-btn ghost" onClick={again}>{mode === "daily" ? t("gm.practice") : t("gm.play_again")}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          {day && <Leaderboard game={GAME} day={day} mode={mode} />}
        </div>
      )}
    </div>
  );
}
