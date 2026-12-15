import { useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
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
  const { t } = useLang();
  const act = canOpen || canPick;
  const open = b.state === "opened" || b.value != null;
  return (
    <div className={`dd-slot ${b.state}${open ? " shown" : ""}`}
      aria-label={t("gm.dd.box_aria", { n: b.i + 1, name: b.name, val: b.value != null ? t("gm.dd.box_val", { v: b.value }) : t("gm.dd.box_hidden"), mine: b.state === "mine" ? t("gm.dd.box_mine") : "" })}>
      <PlayerCard size="xs" interactive={false} player={b.card} rank={b.i + 1} hidden={b.card.overall_score == null ? ["rating"] : false}
        selected={b.state === "mine"} onClick={act ? onClick : undefined} />
      <span className={`dd-val${b.value == null ? " hid" : ""}`}>{b.value != null ? b.value : "?"}{b.state === "mine" ? t("gm.dd.yours") : ""}</span>
    </div>
  );
}

export default function DealOrDunk() {
  const { t } = useLang();
  // Davet bağlantısı (?room=KOD) doğrudan Showdown sekmesini açar.
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "showdown" : "daily"));
  const [variant, setVariant] = useState("classic");
  const [seed, setSeed] = useState(() => newSeed());
  if (mode === "showdown") {
    return <DealShowdown tabs={(
      <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
        <button type="button" aria-pressed={false} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
        <button type="button" aria-pressed={false} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.dd.practice")}</button>
        <button type="button" aria-pressed onClick={() => setMode("showdown")}>{t("gm.dd.showdown")}</button>
      </div>
    )} />;
  }
  return <Run key={`${variant}-${mode}-${seed}`} mode={mode} variant={variant} seed={seed} setMode={setMode} setVariant={setVariant} setSeed={setSeed} />;
}

function Run({ mode, variant, seed, setMode, setVariant, setSeed }) {
  const { t, tp } = useLang();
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
    setToast(r === "copied" ? t("gm.copied") : r === "shared" ? t("gm.shared") : t("gm.copy_fail"));
    setTimeout(() => setToast(""), 2500);
  }

  const g = readGame(GAME);
  const phase = v?.phase;
  const opened = v ? v.boxes.filter((b) => b.state === "opened") : [];
  return (
    <div className="ax dd">
      <SEO title={t("gm.dd.seo_title")} description={t("gm.dd.seo_desc")} path="/basketball/game/deal" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("gm.eyebrow.daily")}</p>
          <h1>{t("gm.dd.h1")}</h1>
          <p className="ax-sub">{lineup ? t("gm.dd.sub_lineup") : t("gm.dd.sub_classic")}</p>
        </div>
        <div className="ax-tabs" role="group" aria-label={t("gm.dd.variant_aria")}>
          <button type="button" aria-pressed={!lineup} onClick={() => setVariant("classic")}>{t("gm.dd.classic")}</button>
          <button type="button" aria-pressed={lineup} onClick={() => setVariant("lineup")}>{t("gm.dd.lineup")}</button>
        </div>
        <div className="ax-tabs" role="group" aria-label={t("gm.mode.aria")}>
          <button type="button" aria-pressed={mode === "daily"} onClick={() => setMode("daily")}>{t("gm.mode.daily")}</button>
          <button type="button" aria-pressed={mode === "practice"} onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.dd.practice")}</button>
          <button type="button" aria-pressed={false} onClick={() => setMode("showdown")}>{t("gm.dd.showdown")}</button>
        </div>
      </div>

      {lineup && (
        <p className="dd-warn" role="note">{t("gm.dd.warn")}</p>
      )}

      {locked && (
        <div className="ax-result">
          <p className="ax-eyebrow">{t("gm.dd.locked")}</p>
          <p className="dd-offer-text">{t("gm.dd.locked_text")}</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={() => setVariant("classic")}>{t("gm.dd.play_classic")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{t("gm.dd.practice_lineup")}</button>
          </div>
        </div>
      )}

      {err && <div className="ax-result" role="alert">{err}</div>}

      {v && phase !== "done" && (
        <div className="ax-bar" aria-live="polite">
          <span>
            {lineup && v.phase !== "stage_done" && t("gm.dd.stage_bar", { pos: v.position, i: v.stage, n: v.stages })}
            {phase === "pick" && t("gm.dd.pick")}
            {phase === "open" && tp("gm.dd.open", v.left, { round: v.round, rounds: v.rounds, left: v.left })}
            {phase === "offer" && t("gm.dd.calling", { round: v.round, rounds: v.rounds })}
            {phase === "final" && t("gm.dd.two_left")}
          </span>
          <span>{t("gm.dd.opened", { n: opened.length })}</span>
        </div>
      )}

      {v && phase === "offer" && v.offer && (
        <div ref={panel} className="ax-result dd-offer" role="dialog" aria-label={t("gm.dd.offer_aria")}>
          <p className="ax-eyebrow">{t("gm.dd.banker")}</p>
          <p className="dd-offer-text">{rich(t("gm.dd.offers"), { player: <strong>{v.offer.season} {v.offer.name}</strong> })}</p>
          <div className="dd-vault"><PlayerCard size="lg" interactive={false} player={v.offer.card} season={v.offer.season} /></div>
          <div className="ax-score">{v.offer.value}</div>
          <p className="ax-note">{t("gm.dd.offer_note")}</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" disabled={busy} onClick={() => act("deal")}>{t("gm.dd.deal")}</button>
            <button type="button" className="ax-btn ghost" disabled={busy} onClick={() => act("dunk")}>{t("gm.dd.dunk")}</button>
          </div>
        </div>
      )}

      {v && phase === "stage_done" && v.stage_result && (
        <div ref={panel} className="ax-result dd-offer">
          <p className="ax-eyebrow">{t("gm.dd.stage_done", { pos: v.position, i: v.stage, n: v.stages })}</p>
          <p className="dd-offer-text">
            {v.stage_result.route === "deal" ? t("gm.dd.route_deal") : v.stage_result.route === "swap" ? t("gm.dd.route_swap") : t("gm.dd.route_keep")}{" "}
            <strong>{v.stage_result.season} {v.stage_result.name}</strong> <span className="ax-note">{t("gm.dd.value", { v: v.stage_result.value })}</span>
          </p>
          <div className="dd-vault"><PlayerCard size="sm" interactive={false} player={v.stage_result.card} season={v.stage_result.season} /></div>
          <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={() => act("next")}>{t("gm.dd.next_pos")}</button></div>
        </div>
      )}

      {v && phase === "final" && (
        <div ref={panel} className="ax-result dd-offer">
          <p className="ax-eyebrow">{t("gm.dd.last")}</p>
          <p className="dd-offer-text">{t("gm.dd.last_text")}</p>
          <div className="ax-actions">
            <button type="button" className="ax-btn" disabled={busy} onClick={() => act("swap")}>{t("gm.dd.swap")}</button>
            <button type="button" className="ax-btn ghost" disabled={busy} onClick={() => act("keep")}>{t("gm.dd.keep")}</button>
          </div>
        </div>
      )}

      {v && phase === "done" && lineup && (
        <div ref={panel} className="ax-result">
          <p className="ax-eyebrow">{t("gm.dd.your_lineup")}</p>
          <div className="ax-score">{v.result.score}</div>
          <p className="ax-note">{t("gm.dd.lineup_note", { par: v.result.par, rel: v.result.score >= v.result.par ? t("gm.dd.above_par") : t("gm.dd.below_par") })}</p>
          <div className="dd-lineup">
            {v.result.players.map((p) => (
              <div key={p.name + p.season} className="dd-lu">
                <PlayerCard size="sm" interactive={false} player={p.card} season={p.season} />
                <span className="ax-note"><strong>{p.pos}</strong> · {t("gm.dd.value", { v: p.value })}</span>
              </div>
            ))}
          </div>
          <p className="ax-note">{t("gm.dd.total_note", { v: v.result.total_value })}</p>
          {v.rank_board && <p className="ax-note">{t("gm.dd.board_rank", { p: v.rank_board.place, n: v.rank_board.of })}</p>}
          {v.played && <p className="ax-note">{t("gm.res.already")}</p>}
          {!v.saved && !v.played && !isLoggedIn && <p className="ax-note">{t("gm.res.signin")}</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">{t("gm.res.streak", { n: g.streak })}</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>{t("gm.share")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? t("gm.dd.practice") : t("gm.dd.new_game")}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          <Leaderboard game={GAME} day={v.day} mode={mode} />
        </div>
      )}

      {v && phase === "done" && !lineup && (
        <div ref={panel} className="ax-result">
          <p className="ax-eyebrow">{v.result.route === "deal" ? t("gm.dd.res_deal", { r: v.result.round }) : v.result.route === "swap" ? t("gm.dd.res_swap") : t("gm.dd.res_keep")}</p>
          <p className="dd-offer-text"><strong>{v.result.season} {v.result.name}</strong></p>
          <div className="dd-vault"><PlayerCard size="lg" interactive={false} player={v.result.card} season={v.result.season} /></div>
          <div className="ax-score">{v.result.score}</div>
          <p className="ax-note">{t("gm.dd.points_note", { best: v.result.best_box })}</p>
          {v.rank_board && <p className="ax-note">{t("gm.dd.board_rank", { p: v.rank_board.place, n: v.rank_board.of })}</p>}
          {v.played && <p className="ax-note">{t("gm.res.already")}</p>}
          {!v.saved && !v.played && !isLoggedIn && <p className="ax-note">{t("gm.res.signin")}</p>}
          {mode === "daily" && g.streak > 0 && <p className="ax-note">{t("gm.res.streak", { n: g.streak })}</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn" onClick={share}>{t("gm.share")}</button>
            <button type="button" className="ax-btn ghost" onClick={() => { setSeed(newSeed()); setMode("practice"); }}>{mode === "daily" ? t("gm.dd.practice") : t("gm.dd.new_game")}</button>
          </div>
          <p className="ax-note" aria-live="polite">{toast}</p>
          <Leaderboard game={GAME} day={v.day} mode={mode} unit=" pts" />
        </div>
      )}

      {v && (
        <div className="dd-grid" role="group" aria-label={t("gm.dd.boxes_aria")}>
          {v.boxes.map((b) => (
            <Box key={b.i} b={b} canPick={phase === "pick"} canOpen={phase === "open" && b.state === "closed"}
              onClick={() => act(phase === "pick" ? "pick" : "open", b.i)} />
          ))}
        </div>
      )}
    </div>
  );
}
