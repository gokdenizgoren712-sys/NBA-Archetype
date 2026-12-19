import { useCallback, useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq } from "../../lib/arcade";
import useMediaQuery from "../../hooks/useMediaQuery";
import { RunMap, RunEnd } from "../../game/franchise/RunScreens";
import ModeScreen from "../../game/franchise/ModeScreen";
import { RaceScreen, RaceEnd } from "../../game/franchise/RaceScreen";
import LeagueRoom from "../../game/franchise/LeagueRoom";
import RoomLobby from "./RoomLobby";
import { codeFromSearch, roomInfo } from "../../lib/rooms";
import { useAuth } from "../../contexts/AuthContext";
import DraftScreen from "../../game/franchise/DraftScreen";
import RosterBoard from "../../game/franchise/RosterBoard";
import { SeasonSim, PlayoffView, SeasonEnd } from "../../game/franchise/SeasonScreens";
import { JokerOffer, JokerStrip } from "../../game/franchise/JokerCards";
import { MarketPanel, TradePanel } from "../../game/franchise/MarketTrade";
import DecisionCard from "../../game/franchise/DecisionCard";
import { parseSavedRun, PHASE_KEY, rosterKey, raceFromSearch } from "../../game/franchise/franchiseModel";
import "../../game/duel/duel.css";
import "../../game/franchise/franchise.css";
import "./arcade.css";

const PATH = "/basketball/game/franchise";
const LS = "pa_franchise_run_v1";
const readRun = () => { try { return parseSavedRun(localStorage.getItem(LS)); } catch { return null; } };
const writeRun = (r) => { try { if (r) localStorage.setItem(LS, JSON.stringify(r)); else localStorage.removeItem(LS); } catch { /* özel mod */ } };
const msg = (e, fb) => (e?.message && !/^Request failed/.test(e.message) ? e.message : fb);

/** Franchise Roguelike (R1): 5 sezonluk koşu. Tüm sonuç/kural sunucuda; burada çizim + niyet. */
export default function Franchise() {
  const { t } = useLang();
  const { isLoggedIn } = useAuth();
  const [meta, setMeta] = useState(null);                 // Front Office (yalnız girişli)
  const [daily, setDaily] = useState(null);
  const [board, setBoard] = useState(null);
  const [league, setLeague] = useState(() => !!codeFromSearch(globalThis.location?.search));          // ?room=KOD ya da "League with friends"
  const [raceCode] = useState(() => raceFromSearch(globalThis.location?.search));      // ?race=<kod>
  const [run, setRun] = useState(null);                 // {run_id, token}
  const [view, setView] = useState(null);
  const [saved, setSaved] = useState(() => readRun());
  const [mine, setMine] = useState(null);               // girişli: sunucudaki bitmemiş koşu
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const loop = useRef(false);
  const mobile = useMediaQuery("(max-width: 640px)");

  useEffect(() => {                                       // girişliyse sunucudan devam eden koşu (token'sız, sahip kimliğiyle)
    let live = true;
    arcadeReq("GET", "/franchise/mine").then((r) => { if (live) setMine(r.run); }).catch(() => {});
    return () => { live = false; };
  }, []);

  const loadSide = useCallback(async () => {                 // meta + günlük durum + günlük tablo
    const get = (p) => arcadeReq("GET", p).catch(() => null);
    const [m, d, b] = await Promise.all([isLoggedIn ? get("/franchise/meta") : null, get("/franchise/daily/today"), get("/franchise/daily/board")]);
    setMeta(m); setDaily(d); setBoard(b);
  }, [isLoggedIn]);
  useEffect(() => { queueMicrotask(loadSide); }, [loadSide]);

  const unlock = async (key) => {
    setBusy(true); setErr("");
    try { await arcadeReq("POST", "/franchise/meta/unlock", { body: { key } }); await loadSide(); }
    catch (e) { setErr(msg(e, t("fr_err_act"))); } finally { setBusy(false); }
  };
  const startDaily = async () => {
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", "/franchise/daily/start");
      const next = { run_id: r.run_id, token: r.token };
      writeRun(next); setSaved(next); setRun(next); setView(r.view);
    } catch (e) { setErr(msg(e, t("fr_err_new"))); } finally { setBusy(false); }
  };

  useEffect(() => {                                       // ?room= başka bir oyunun odasıysa (ör. düello) lig ekranı açılmasın
    const code = codeFromSearch(globalThis.location?.search);
    if (!code) return undefined;
    let live = true;
    roomInfo(code).then((r) => { if (live && r.game !== "franchise-league") setLeague(false); }).catch(() => {});
    return () => { live = false; };
  }, []);

  const startRace = async (code) => {
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", `/franchise/race/${encodeURIComponent(code)}/start`);
      const next = { run_id: r.run_id, token: r.token };
      writeRun(next); setSaved(next); setRun(next); setView(r.view);
      const u = new URL(globalThis.location.href); u.searchParams.delete("race"); globalThis.history.replaceState(null, "", u);   // ilerleyen koşuda adres temiz
    } catch (e) { setErr(msg(e, t("fr_err_new"))); } finally { setBusy(false); }
  };

  const resumeInfo = saved ? { label: "" } : mine ? { label: `${t("fr_season")} ${mine.season} · ${t(PHASE_KEY[mine.phase])}` } : null;

  const newRun = async (body) => {
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", "/franchise/new", { body: body || {} });
      const next = { run_id: r.run_id, token: r.token };
      writeRun(next); setSaved(next); setRun(next); setView(r.view);
    } catch (e) { setErr(msg(e, t("fr_err_new"))); } finally { setBusy(false); }
  };

  const resume = async () => {
    setBusy(true); setErr("");
    try {
      const r0 = saved || (mine ? { run_id: mine.run_id, token: undefined } : null);
      const r = await arcadeReq("GET", `/franchise/${r0.run_id}`, { params: { token: r0.token } });
      setRun(r0); setView(r.view);
    } catch (e) { writeRun(null); setSaved(null); setErr(msg(e, t("fr_err_resume"))); } finally { setBusy(false); }
  };

  const act = useCallback(async (action) => {
    if (!run) return null;
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", `/franchise/${run.run_id}/act`, { body: { token: run.token, action } });
      setView(r.view);
      if (r.view.phase === "finished") { writeRun(null); setSaved(null); }
      return r.view;
    } catch (e) { setErr(msg(e, t("fr_err_act"))); return null; } finally { setBusy(false); }
  }, [run, t]);

  const simAll = async () => {                            // blokları sırayla çağır (istemci ilerleme görür)
    if (loop.current) return;
    loop.current = true;
    try {
      let v = view;
      for (let i = 0; i < 16 && v && v.phase === "regular" && !v.pending_decision; i++) v = await act({ type: "sim_block" });   // karar anında durur
    } finally { loop.current = false; }
  };

  const previewStrength = useCallback((ids) => arcadeReq("POST", `/franchise/${run.run_id}/strength`, { body: { ids, token: run.token } }), [run]);
  const leave = () => { setRun(null); setView(null); setErr(""); loadSide(); };

  return (
    <div className="ax duel fr">
      <SEO title="Franchise Roguelike — build a dynasty" description="Start with a weak roster, draft prospects, manage the cap and fight through five seasons. Every number comes from real player data." path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("fr_eyebrow")}</p>
          <h1>{t("fr_title")}</h1>
          {view && <p className="ax-sub">{t("fr_season")} {view.season}/{view.seasons} · {t(PHASE_KEY[view.phase])} · {t("fr_score")} <b>{view.score}</b></p>}
        </div>
        {view && <button type="button" className="ax-btn ghost" onClick={leave}>{t("fr_exit")}</button>}
      </div>
      {league && !view ? (
        <RoomLobby game="franchise-league" title={t("fr_lg_title")} path={PATH} lobbyExtra={() => <p className="ax-note">{t("fr_lg_sub")}</p>}>
          {({ room, send, msLeft }) => <LeagueRoom room={room} send={send} msLeft={msLeft} path={PATH} />}
        </RoomLobby>
      ) : !view && raceCode ? <RaceScreen code={raceCode} onPlay={startRace} busy={busy} error={err} /> : !view ? <ModeScreen meta={meta} daily={daily} board={board} onStart={newRun} onDaily={startDaily} onUnlock={unlock} onLeague={() => setLeague(true)} onResume={resume} resume={resumeInfo} busy={busy} error={err} /> : (
        <>
          <RunMap view={view} compact={mobile && ["draft", "roster", "regular", "playoffs"].includes(view.phase)} />
          {err && <p className="duel-err" role="alert">{err}</p>}
          {view.phase === "draft" && <DraftScreen key={`d${view.season}`} view={view} busy={busy} onPick={(id) => act({ type: "draft_pick", id })} />}
          {view.phase === "roster" && (
            <div className="fr-hub">
              {view.joker_offer && <JokerOffer key={`jo${view.season}`} view={view} busy={busy} onPick={(id, drop) => act({ type: "joker_pick", id, ...(drop ? { drop } : {}) })} />}
              {(view.jokers.length > 0 || view.joker_offer) && <JokerStrip view={view} busy={busy} onDrop={(id) => act({ type: "joker_drop", id })} />}
              <RosterBoard key={`r${view.season}:${rosterKey(view)}`} view={view} busy={busy} error="" onStrength={previewStrength}
                onConfirm={(order) => act({ type: "set_roster", order })} />
              {view.market && <details open={!view.market.bought}><summary>{t("fr_mk_title")}</summary>
                <MarketPanel key={`m${view.season}:${view.market.bought}`} view={view} busy={busy} onBuy={(id, drop) => act({ type: "market_buy", id, ...(drop.length ? { drop } : {}) })} /></details>}
              <details><summary>{t("fr_td_title")} · {t("fr_td_tokens", { n: view.trade.left })}</summary>
                <TradePanel key={`t${view.season}:${view.trade.left}:${view.trade.offer ? 1 : 0}`} view={view} busy={busy}
                  onPropose={(give, team) => act({ type: "trade_propose", give, team })} onAnswer={(ok) => act({ type: ok ? "trade_accept" : "trade_decline" })} /></details>
            </div>
          )}
          {view.phase === "regular" && view.pending_decision && <DecisionCard view={view} busy={busy} onChoose={(choice, id) => act({ type: "decision_choose", choice, ...(id ? { id } : {}) })} />}
          {view.phase === "regular" && view.jokers.length > 0 && <JokerStrip view={view} busy={busy} />}
          {view.phase === "regular" && <SeasonSim view={view} busy={busy} onSim={() => act({ type: "sim_block" })} onSimAll={simAll} />}
          {(view.phase === "playoffs" || view.phase === "season_end") && <PlayoffView view={view} busy={busy} onTactic={(tactic) => act({ type: "series_tactic", tactic })} />}
          {view.phase === "season_end" && <SeasonEnd view={view} busy={busy} last={view.season >= view.seasons} onNext={() => act({ type: "next_season" })} />}
          {view.phase === "finished" && <><RunEnd view={view} onNew={() => { leave(); }} /><RaceEnd view={view} runId={run?.run_id} token={run?.token} /></>}
        </>
      )}
    </div>
  );
}
