import { useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useAuth } from "../../contexts/AuthContext";
import PlayerCard from "../../components/PlayerCard";
import { codeFromSearch } from "../../lib/rooms";
import DealShowdown from "./DealShowdown";
import { arcadeReq, istanbulToday, newSeed, readGame, recordDaily, shareText } from "../../lib/arcade";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAMES = { classic: "deal", lineup: "deal-lineup" };
const sessionKey = (variant) => `pa_deal_session_v1_${variant}`;

const loadSession = (variant) => { try { return JSON.parse(localStorage.getItem(sessionKey(variant)) || "{}"); } catch { return {}; } };
const saveSession = (variant, day, id) => { try { localStorage.setItem(sessionKey(variant), JSON.stringify({ day, id })); } catch { /* özel mod */ } };

// Kutu = gerçek PlayerCard (xs). Kapalı kutuda rating "?" (API overall_score'u zaten göndermez); açılınca gerçek rating +
// altında oyun değeri. Kendi kutun "mine" olarak seçili çerçeveli.
function Box({ b, onClick, canOpen, canPick }) {
  const act = canOpen || canPick;
  const open = b.state === "opened" || b.value != null;
  return (
    <div className={`dd-slot ${b.state}${open ? " shown" : ""}`}
      aria-label={`Box ${b.i + 1}: ${b.name}${b.value != null ? `, value ${b.value}` : ", value hidden"}${b.state === "mine" ? ", your box" : ""}`}>
      <PlayerCard size="xs" interactive={false} player={b.card} rank={b.i + 1} hidden={b.card.overall_score == null ? ["rating"] : false}
        selected={b.state === "mine"} onClick={act ? onClick : undefined} />
      <span className={`dd-val${b.value == null ? " hid" : ""}`}>{b.value != null ? b.value : "?"}{b.state === "mine" ? " · yours" : ""}</span>
    </div>
  );
}

export default function DealOrDunk() {
  // Davet bağlantısı (?room=KOD) doğrudan Showdown sekmesini açar.
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "showdown" : "daily"));
  const [variant, setVariant] = useState("classic");
  const [seed, setSeed] = useState(() => newSeed());
  if (mode === "showdown") {
    return <DealShowdown tabs={(
      <div className="ax-tabs" role="group" aria-label="Mode">
        <button type="button" aria-pressed={false} onClick={() => setMode("daily")}>Daily</button>
        <button type="button" aria-pressed={false} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>Practice</button>
        <button type="button" aria-pressed onClick={() => setMode("showdown")}>Showdown</button>
      </div>
    )} />;
  }
  return <Run key={`${variant}-${mode}-${seed}`} mode={mode} variant={variant} seed={seed} setMode={setMode} setVariant={setVariant} setSeed={setSeed} />;
}

function Run({ mode, variant, seed, setMode, setVariant, setSeed }) {
  const { isLoggedIn } = useAuth();
  const GAME = GAMES[variant];
  const lineup = variant === "lineup";
  // Misafirde günlük Lineup, günün Classic oyunu bitince açılır (girişlide sunucu zorlar).
  const locked = lineup && mode === "daily" && !isLoggedIn && readGame(GAMES.classic).last?.day !== istanbulToday();
  const [v, setV] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");
  const panel = useRef(null);
  const phaseNow = v?.phase;

  // Teklif / son karar paneli ekran dışında kalmasın (telefonda kutular uzun).
  useEffect(() => {
    if (phaseNow === "offer" || phaseNow === "final" || phaseNow === "done" || phaseNow === "stage_done") panel.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [phaseNow]);

  useEffect(() => {
    let off = false;
    if (locked) return undefined;
    (async () => {
      try {
        const saved = mode === "daily" ? loadSession(variant) : {};
        const r = await arcadeReq("POST", "/deal/start", { body: { variant, mode, seed: mode === "practice" ? seed : undefined, session: saved.id } });
        if (off) return;
        if (mode === "daily") saveSession(variant, r.day, r.session);
        setV(r);
      } catch (e) { if (!off) setErr(e.message); }
    })();
    return () => { off = true; };
  }, [mode, variant, seed, isLoggedIn, locked]);

  async function act(action, box) {
    if (busy || !v) return;
    setBusy(true); setErr(null);
    try {
      const r = await arcadeReq("POST", "/deal/act", { body: { session: v.session, action, box } });
      setV(r);
      if (r.phase === "done" && mode === "daily") recordDaily(GAME, { day: r.day, score: r.result.score, results: [] });
    } catch (e) { setErr(e.message); }
    finally { setBusy(false); }
  }

  async function share() {
    const r = await shareText(v.share);
    setToast(r === "copied" ? "Copied to clipboard" : r === "shared" ? "Shared" : "Could not copy — select the text manually");
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  const phase = v?.phase;
  const opened = v ? v.boxes.filter((b) => b.state === "opened") : [];
  return (
    <div className="ax dd">
      <SEO title="Deal or Dunk — Daily NBA game" description="Pick a box, open the board, and decide: take the banker's player or dunk on. 26 player-seasons, one best decision." path="/basketball/game/deal" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">Daily games</p>
          <h1>Deal or Dunk</h1>
          <p className="ax-sub">{lineup
            ? "Five short rounds, one per position. Your final score is the lineup's chemistry — not the total value."
            : "26 boxes, each a player-season — values are hidden. Keep your box or take the banker's offer."}</p>
        </div>
        <div className="ax-tabs" role="group" aria-label="Game">
          <button type="button" aria-pressed={!lineup} onClick={() => setVariant("classic")}>Classic</button>
          <button type="button" aria-pressed={lineup} onClick={() => setVariant("lineup")}>Lineup</button>
        </div>
        <div className="ax-tabs" role="group" aria-label="Mode">
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>Daily</button>
          <button type="button" aria-pressed={mode === "practice"} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>Practice</button>
          <button type="button" aria-pressed={false} onClick={() => setMode("showdown")}>Showdown</button>
        </div>
      </div>

      {lineup && (
        <p className="dd-warn" role="note">Heads up: in Lineup mode the final score is how well your five players fit together (archetype chemistry), not how
          valuable they are. Chasing value alone can lose.</p>
      )}

      {locked && (
        <div className="ax-result">
          <p className="ax-eyebrow">Locked</p>
          <p className="dd-offer-text">Finish today's Classic game to unlock Daily Lineup — or try Practice.</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={() => setVariant("classic")}>Play Classic</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>Practice Lineup</button>
          </div>
        </div>
      )}

      {err && <div className="ax-result" role="alert">{err}</div>}

      {v && phase !== "done" && (
        <div className="ax-bar" aria-live="polite">
          <span>
            {lineup && v.phase !== "stage_done" && `${v.position} · stage ${v.stage}/${v.stages} · `}
            {phase === "pick" && "Pick your box"}
            {phase === "open" && `Round ${v.round}/${v.rounds} · open ${v.left} more ${v.left === 1 ? "box" : "boxes"}`}
            {phase === "offer" && `Round ${v.round}/${v.rounds} · the banker is calling`}
            {phase === "final" && "Two boxes left"}
          </span>
          <span>{opened.length} opened</span>
        </div>
      )}

      {v && phase === "offer" && v.offer && (
        <div ref={panel} className="ax-result dd-offer" role="dialog" aria-label="Banker offer">
          <p className="ax-eyebrow">The Banker</p>
          <p className="dd-offer-text">The Banker offers <strong>{v.offer.season} {v.offer.name}</strong> — Deal or Dunk?</p>
          <div className="dd-vault"><PlayerCard size="lg" interactive={false} player={v.offer.card} season={v.offer.season} /></div>
          <div className="ax-score">{v.offer.value}</div>
          <p className="ax-note">value of the offered player (boxes you opened are shown below)</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" disabled={busy} onClick={() => act("deal")}>Deal</button>
            <button type="button" className="ax-btn ghost" disabled={busy} onClick={() => act("dunk")}>Dunk</button>
          </div>
        </div>
      )}

      {v && phase === "stage_done" && v.stage_result && (
        <div ref={panel} className="ax-result dd-offer">
          <p className="ax-eyebrow">{v.position} done · {v.stage}/{v.stages}</p>
          <p className="dd-offer-text">
            {v.stage_result.route === "deal" ? "You took the deal:" : v.stage_result.route === "swap" ? "You swapped and got:" : "You kept your box:"}{" "}
            <strong>{v.stage_result.season} {v.stage_result.name}</strong> <span className="ax-note">value {v.stage_result.value}</span>
          </p>
          <div className="dd-vault"><PlayerCard size="sm" interactive={false} player={v.stage_result.card} season={v.stage_result.season} /></div>
          <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={() => act("next")}>Next position →</button></div>
        </div>
      )}

      {v && phase === "final" && (
        <div ref={panel} className="ax-result dd-offer">
          <p className="ax-eyebrow">Last decision</p>
          <p className="dd-offer-text">Two boxes left — yours and one more. Swap, or keep yours?</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" disabled={busy} onClick={() => act("swap")}>Swap</button>
            <button type="button" className="ax-btn ghost" disabled={busy} onClick={() => act("keep")}>Keep mine</button>
          </div>
        </div>
      )}

      {v && phase === "done" && lineup && (
        <div ref={panel} className="ax-result">
          <p className="ax-eyebrow">Your lineup</p>
          <div className="ax-score">{v.result.score}</div>
          <p className="ax-note">lineup score (par for these boxes: {v.result.par}) · {v.result.score >= v.result.par ? "above par" : "below par"}</p>
          <div className="dd-lineup">
            {v.result.players.map((p) => (
              <div key={p.name + p.season} className="dd-lu">
                <PlayerCard size="sm" interactive={false} player={p.card} season={p.season} />
                <span className="ax-note"><strong>{p.pos}</strong> · value {p.value}</span>
              </div>
            ))}
          </div>
          <p className="ax-note">Total value {v.result.total_value} — it does not count towards your score.</p>
          {v.rank_board && <p className="ax-note">Board rank {v.rank_board.place} of {v.rank_board.of}</p>}
          {v.played && <p className="ax-note">You already played today.</p>}
          {!v.saved && !v.played && !isLoggedIn && <p className="ax-note">Sign in to put your score on the leaderboard.</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">🔥 {g.streak}-day streak</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>Share</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? "Practice" : "New game"}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          <Leaderboard game={GAME} day={v.day} mode={mode} />
        </div>
      )}

      {v && phase === "done" && !lineup && (
        <div ref={panel} className="ax-result">
          <p className="ax-eyebrow">{v.result.route === "deal" ? `You took the deal in round ${v.result.round}` : v.result.route === "swap" ? "You swapped boxes" : "You kept your box"}</p>
          <p className="dd-offer-text"><strong>{v.result.season} {v.result.name}</strong></p>
          <div className="dd-vault"><PlayerCard size="lg" interactive={false} player={v.result.card} season={v.result.season} /></div>
          <div className="ax-score">{v.result.score}</div>
          <p className="ax-note">points · the best box on the board was {v.result.best_box}</p>
          {v.rank_board && <p className="ax-note">Board rank {v.rank_board.place} of {v.rank_board.of}</p>}
          {v.played && <p className="ax-note">You already played today.</p>}
          {!v.saved && !v.played && !isLoggedIn && <p className="ax-note">Sign in to put your score on the leaderboard.</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">🔥 {g.streak}-day streak</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>Share</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? "Practice" : "New game"}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          <Leaderboard game={GAME} day={v.day} mode={mode} unit=" pts" />
        </div>
      )}

      {v && (
        <div className="dd-grid" role="group" aria-label="Boxes">
          {v.boxes.map((b) => (
            <Box key={b.i} b={b} canPick={phase === "pick"} canOpen={phase === "open" && b.state === "closed"}
              onClick={() => act(phase === "pick" ? "pick" : "open", b.i)} />
          ))}
        </div>
      )}
    </div>
  );
}
