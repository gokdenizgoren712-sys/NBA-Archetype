import { useCallback, useEffect, useRef, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq } from "../../lib/arcade";
import { codeFromSearch, roomInfo } from "../../lib/rooms";
import RoomLobby from "./RoomLobby";
import { DeckPicker, OnlineMatch } from "../../game/duel/OnlineDuel";
import DeckBuilder from "../../game/duel/DeckBuilder";
import MatchBoard from "../../game/duel/MatchBoard";
import RankedDuel from "../../game/duel/RankedDuel";
import CupRoom from "../../game/duel/CupRoom";
import DailyDuel from "../../game/duel/DailyDuel";
import HistoryDuel from "../../game/duel/HistoryDuel";
import { DECK_SIZE, canAdd, parseSavedDeck } from "../../game/duel/duelModel";
import "../../game/duel/duel.css";
import "./arcade.css";

const PATH = "/basketball/game/duel";
const LS = "pa_duel_deck_v1";
const readSaved = () => { try { return parseSavedDeck(localStorage.getItem(LS)); } catch { return null; } };
const writeSaved = (v) => { try { localStorage.setItem(LS, JSON.stringify(v)); } catch { /* özel mod */ } };
const msg = (e, fb) => (e?.message && !/^Request failed/.test(e.message) ? e.message : fb);

/** Card Duel (tek oyunculu): deste kur → AI'ya karşı 4 çeyrek. Tüm kural/değer sunucuda; burada çizim + niyet. */
export default function CardDuel() {
  const { t } = useLang();
  const [stage, setStage] = useState("build");
  // davet bağlantısı (?room=KOD) doğrudan "Play a friend" sekmesini açar
  const [mode, setMode] = useState(() => (codeFromSearch(globalThis.location?.search) ? "friend" : "ai"));
  const [editing, setEditing] = useState(false);           // friend: deste kurucuya git (oda arkada kalır, ?room= adreste)
  const [roomChoice, setRoomChoice] = useState("mine");
  const [rankedRoom, setRankedRoom] = useState(false);     // dereceli eşleşme bulundu: oda (card-duel) açılır
  const [seasons, setSeasons] = useState([]); const [season, setSeason] = useState("");
  const [cap, setCap] = useState(0);
  const [pool, setPool] = useState([]); const [poolSeason, setPoolSeason] = useState("");
  const [deck, setDeck] = useState([]); const [level, setLevel] = useState("medium");
  const [presets, setPresets] = useState([]);
  const [strengthRaw, setStrength] = useState({ key: "", v: null });
  const [match, setMatch] = useState(null);
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const saved = useRef(readSaved());

  // sezon listesi + kayıtlı deste (kart id'leri sunucudan yeniden çözülür: değerler güncel kalır)
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const s = await arcadeReq("GET", "/duel/seasons");
        if (!live) return;
        setSeasons(s.seasons); setCap(s.salary_cap);
        setSeason(saved.current?.season && s.seasons.includes(saved.current.season) ? saved.current.season : s.current);
        if (saved.current) {
          setLevel(saved.current.level);
          const cs = await Promise.all(saved.current.ids.map((id) => arcadeReq("GET", `/cards/${encodeURIComponent(id)}`).catch(() => null)));
          if (live) setDeck(cs.filter(Boolean));
        }
      } catch (e) { if (live) { setErr(msg(e, t("duel_err_load"))); setPoolSeason("none"); } }
    })();
    return () => { live = false; };
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!season) return;
    let live = true;
    Promise.all([arcadeReq("GET", "/cards", { params: { season, limit: 500 } }), arcadeReq("GET", "/duel/presets", { params: { season } })])
      .then(([c, p]) => { if (live) { setPool(c.cards); setPresets(p.presets); setCap(p.salary_cap); setPoolSeason(season); setErr(""); } })
      .catch((e) => { if (live) { setPoolSeason(season); setErr(msg(e, t("duel_err_load"))); } });
    return () => { live = false; };
  }, [season]);   // eslint-disable-line react-hooks/exhaustive-deps

  // davet bağlantısı bir Cup odasına aitse sekmeyi "Cup" yap (oda oyunu sunucudan)
  useEffect(() => {
    const code = codeFromSearch(globalThis.location?.search);
    if (!code) return undefined;
    let live = true;
    roomInfo(code).then((r) => { if (live && r.game === "card-duel-cup") setMode("cup"); }).catch(() => {});
    return () => { live = false; };
  }, []);

  useEffect(() => { if (deck.length) writeSaved({ ids: deck.map((c) => c.id), level, season }); }, [deck, level, season]);

  // deste kurucu: en iyi beşli önizlemesi (6+ kart)
  const deckKey = deck.map((c) => c.id).join("|");
  useEffect(() => {
    if (deck.length <= 5) return undefined;
    let live = true;
    arcadeReq("POST", "/duel/strength", { body: { card_ids: deck.map((c) => c.id) } }).then((r) => { if (live) setStrength({ key: deckKey, v: r }); }).catch(() => {});
    return () => { live = false; };
  }, [deckKey]);   // eslint-disable-line react-hooks/exhaustive-deps
  const strength = deck.length > 5 && strengthRaw.key === deckKey ? strengthRaw.v : null;
  const loading = poolSeason !== season;

  const minSalary = pool.length ? Math.min(...pool.map((c) => c.salary)) : 0;
  const add = (c) => { const why = canAdd(deck, c, cap, minSalary); if (!why) setDeck((d) => [...d, c]); else setErr(t(`duel_why_${why}`)); };
  const remove = (c) => { setErr(""); setDeck((d) => d.filter((x) => x.id !== c.id)); };

  const loadPreset = (p) => { setErr(""); setDeck(p.cards.slice(0, DECK_SIZE)); };

  const start = async () => {
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", "/duel/single", { body: { deck: deck.map((c) => c.id), level, season } });
      setMatch(r); setStage("play");
    } catch (e) { setErr(msg(e, t("duel_err_start"))); } finally { setBusy(false); }
  };

  const move = useCallback(async (mv) => {
    if (!match || busy) return;
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", `/duel/single/${match.match_id}/move`, { body: { move: mv } });
      setMatch((m) => ({ ...m, view: r.view, new_log: r.new_log, saved: r.saved }));
    } catch (e) { setErr(msg(e, t("duel_err_move"))); } finally { setBusy(false); }
  }, [match, busy, t]);

  const previewStrength = useCallback((ids) => arcadeReq("POST", "/duel/strength", { body: { card_ids: ids } }), []);

  const tabs = (
    <div className="ax-tabs" role="group" aria-label={t("duel_mode")}>
      <button type="button" aria-pressed={mode === "ai"} onClick={() => { setMode("ai"); setEditing(false); }}>{t("duel_tab_ai")}</button>
      <button type="button" aria-pressed={mode === "friend"} onClick={() => setMode("friend")}>{t("duel_tab_friend")}</button>
      <button type="button" aria-pressed={mode === "ranked"} onClick={() => { setMode("ranked"); setEditing(false); }}>{t("duel_tab_ranked")}</button>
      <button type="button" aria-pressed={mode === "cup"} onClick={() => { setMode("cup"); setEditing(false); }}>{t("duel_tab_cup")}</button>
      <button type="button" aria-pressed={mode === "daily"} onClick={() => { setMode("daily"); setEditing(false); }}>{t("duel_tab_daily")}</button>
      <button type="button" aria-pressed={mode === "history"} onClick={() => { setMode("history"); setEditing(false); }}>{t("duel_tab_history")}</button>
    </div>
  );
  const friend = mode === "friend" || mode === "cup" || mode === "ranked" || mode === "history";     // oda tabanlı sekmeler: deste kurucu "kullan" modunda
  const builder = (
    <DeckBuilder seasons={seasons} season={season} onSeason={setSeason} pool={pool} loading={loading} deck={deck} onAdd={add} onRemove={remove}
      onClear={() => { setDeck([]); setErr(""); }} cap={cap} minSalary={minSalary} presets={presets} onPreset={loadPreset} level={level} onLevel={setLevel}
      strength={strength} onStart={friend ? () => { setEditing(false); setRoomChoice("mine"); } : start} starting={!friend && busy} error={err}
      startLabel={friend ? t("duel_use_deck") : undefined} hideLevel={friend} />
  );
  return (
    <div className={`ax duel${stage === "play" && !friend ? " duel-play" : ""}`}>
      <SEO title="Card Duel — NBA card battle" description="Build a 12-card deck under the salary cap and play a four-quarter tactical duel against an AI coach or a friend. Every card value comes from real player data." path={PATH} />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{t("duel_eyebrow")}</p>
          <h1>{t("duel_title")}</h1>
          <p className="ax-sub">{friend ? t("duel_sub_friend") : stage === "build" ? t("duel_sub_build") : t("duel_sub_play")}</p>
        </div>
        {stage === "build" && !rankedRoom && tabs}
      </div>
      {mode === "daily" ? <DailyDuel /> : friend
        ? (editing ? builder : mode === "history" ? (
          <HistoryDuel deck={deck} presets={presets} cap={cap} choice={roomChoice} onChoice={setRoomChoice} onEdit={() => setEditing(true)} />
        ) : mode === "ranked" ? (rankedRoom ? (
          <RoomLobby game="card-duel" title={t("duel_title")} path={PATH} hideReady startReady={() => false}>
            {({ room, send, msLeft }) => <OnlineMatch room={room} send={send} msLeft={msLeft} path={PATH} />}
          </RoomLobby>) : (
          <RankedDuel deck={deck} presets={presets} cap={cap} choice={roomChoice} onChoice={setRoomChoice} onEdit={() => setEditing(true)}
            onMatched={(code) => { const u = new URL(globalThis.location.href); u.searchParams.set("room", code); globalThis.history.replaceState(null, "", u); setRankedRoom(true); }} />))
        : mode === "cup" ? (
          <RoomLobby game="card-duel-cup" title={t("duel_cup_title")} path={PATH} hideReady
            startReady={(room) => Object.values(room.game_view?.deck_ready || {}).filter(Boolean).length >= 3}
            lobbyExtra={({ room, send }) => <><p className="ax-note">{t("duel_cup_sub")}</p><DeckPicker room={room} send={send} deck={deck} presets={presets} choice={roomChoice} onChoice={setRoomChoice} cap={cap}
              onEdit={() => setEditing(true)} /></>}>
            {({ room, send, msLeft }) => <CupRoom room={room} send={send} msLeft={msLeft} path={PATH} />}
          </RoomLobby>) : (
          <RoomLobby game="card-duel" title={t("duel_title")} path={PATH} hideReady
            startReady={(room) => Object.values(room.game_view?.deck_ready || {}).filter(Boolean).length >= 2}
            lobbyExtra={({ room, send }) => <DeckPicker room={room} send={send} deck={deck} presets={presets} choice={roomChoice} onChoice={setRoomChoice} cap={cap}
              onEdit={() => setEditing(true)} />}>
            {({ room, send, msLeft }) => <OnlineMatch room={room} send={send} msLeft={msLeft} path={PATH} />}
          </RoomLobby>))
        : stage === "build"
          ? builder
          : match && <MatchBoard view={match.view} opponent={match.opponent} onMove={move} onStrength={previewStrength} busy={busy} error={err}
              onAgain={start} onEdit={() => { setStage("build"); setMatch(null); setErr(""); }} />}
    </div>
  );
}
