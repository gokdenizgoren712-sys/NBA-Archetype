import { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { useAuth } from "../contexts/AuthContext";
import { useLang } from "../contexts/LanguageContext";
import { useGameSocket } from "../hooks/useGameSocket";
import { ERAS } from "../game/eras";
import { OnlineBoard, OnlineLive } from "../game/ui/OnlineUi";
import { RoomGate } from "../game/ui/RoomUi";
import "../game/game.css";
import { errorText } from "../i18n/apiError";

// ── Online Opponent ───────────────────────────────────────────────────────
// İki giriş yolu, ikisi de aynı Salary Cap kuralıyla ve aynı best-of-7 motoruyla bitiyor:
//   1) LIVE   — sıraya gir, başka bir oyuncuyla eşleş, canlı snake draft.
//   2) BOARD  — Salary Cap leaderboard'unun ilk 25'inden bir kadro seç, o DONMUŞ
//               kadroya karşı tek başına draft yap.
// Ekranlar game/ui/OnlineUi.jsx'te; burada yalnız ağ ve durum var.

const SLOTS = ["PG", "SG", "SF", "PF", "C", "B1", "B2", "B3", "B4"];
const parseRoster = (entry) => (Array.isArray(entry?.roster) ? entry.roster : []);

export default function OnlineGame() {
  const { t } = useLang();
  const RULES = t("gm.on.rules_line");
  const sportLabel = t("gm.sel.sport.basketball");
  const { user, isLoggedIn, token } = useAuth();
  const navigate = useNavigate();

  const [tab, setTab] = useState("board");        // "live" | "board"
  const [queueState, setQueueState] = useState("idle"); // idle | searching | found
  const [elapsed, setElapsed] = useState(0);
  const [queueSize, setQueueSize] = useState(null);
  const [opponent, setOpponent] = useState(null);
  const [matchedRoomCode, setMatchedRoomCode] = useState(null);
  const [challenging, setChallenging] = useState(false);
  const tickRef = useRef(null);

  const [entries, setEntries] = useState(null);
  const [selected, setSelected] = useState(null);
  const [notice, setNotice] = useState("");

  // /api/game/board: leaderboard'un tam-oyuncu-satırlı hâli (roster_json'ı
  // olan salarycap kayıtları) — computeLineupFit/buildMatchup için gereken
  // arketip skorları, sezon, maliyet burada geliyor (bkz. INTEGRATION: resolve-roster).
  useEffect(() => {
    let alive = true;
    fetch("/api/game/board?limit=25")
      .then(r => r.json())
      .then(d => { if (alive) setEntries(d.entries || []); })
      .catch(() => { if (alive) setEntries([]); });
    return () => { alive = false; };
  }, []);

  useEffect(() => () => clearInterval(tickRef.current), []);

  // INTEGRATION: matchmaking-join / matchmaking-leave — kuyruk WS'i sadece
  // arama sürerken açık (queueState !== "idle"), useGameSocket kendi
  // reconnect'ini kendi hallediyor (With a Friend'deki aynı kanca).
  const onMmMessage = useCallback((data) => {
    if (data.type === "queue") {
      setQueueSize(data.size);
    } else if (data.type === "matched") {
      clearInterval(tickRef.current);
      setMatchedRoomCode(data.room_code);
      setOpponent(data.opponent || null);
      setQueueState("found");
    } else if (data.type === "error" || data.type === "fatal") {
      setNotice(data.message || t("gm.on.mm_error"));
      setQueueState("idle");
      clearInterval(tickRef.current);
    }
  }, [t]);

  const { fatalError: mmFatalError } = useGameSocket(
    queueState !== "idle" ? "/ws/game/matchmaking" : null,
    token,
    { onMessage: onMmMessage },
  );

  // Faz3-M6 savunma katmanı: "fatal" mesajı bir sebeple hiç gelmezse (ör.
  // sunucu accept() sonrası send_json'dan önce çökerse) useGameSocket'in
  // kendi kapanış-kodu tespiti yine de burayı tetikler — arama sonsuza
  // dek "Searching…" göstermesin diye.
  useEffect(() => {
    if (!mmFatalError) return;
    setNotice(mmFatalError.message);
    setQueueState("idle");
    clearInterval(tickRef.current);
  }, [mmFatalError]);

  const startQueue = useCallback(() => {
    if (!isLoggedIn) { setNotice(t("gm.on.login_play")); return; }
    setNotice("");
    setQueueState("searching");
    setElapsed(0);
    clearInterval(tickRef.current);
    tickRef.current = setInterval(() => setElapsed(e => e + 1), 1000);
    fetch("/api/game/matchmaking/join", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ wheel_mode: "round" }),
    })
      .then(r => r.json().then(d => ({ ok: r.ok, d })))
      .then(({ ok, d }) => {
        if (!ok) throw new Error(errorText(t, d) || "Could not join queue");
        setQueueSize(d.queue_size ?? null);
      })
      .catch(e => {
        clearInterval(tickRef.current);
        setQueueState("idle");
        setNotice(e.message);
      });
  }, [isLoggedIn, token, t]);

  const cancelQueue = useCallback(() => {
    clearInterval(tickRef.current);
    setQueueState("idle");
    setElapsed(0);
    setOpponent(null);
    setMatchedRoomCode(null);
    fetch("/api/game/matchmaking", { method: "DELETE", headers: { Authorization: `Bearer ${token}` } }).catch(() => {});
  }, [token]);

  const acceptMatch = useCallback(() => {
    if (!matchedRoomCode) return;
    navigate(`/basketball/game/friend?room=${matchedRoomCode}`);
  }, [matchedRoomCode, navigate]);

  const challengeBoard = useCallback(() => {
    if (!selected) return;
    if (!isLoggedIn) { setNotice(t("gm.on.login_record")); return; }
    setNotice("");
    setChallenging(true);
    fetch("/api/game/challenge", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ entry_id: selected.id }),
    })
      .then(r => r.json().then(d => ({ ok: r.ok, d })))
      .then(({ ok, d }) => {
        if (!ok) throw new Error(errorText(t, d) || "Could not start challenge");
        navigate(`/basketball/game/friend?room=${d.room_code}`);
      })
      .catch(e => setNotice(e.message))
      .finally(() => setChallenging(false));
  }, [selected, isLoggedIn, token, navigate, t]);

  const eraLabel = (e) => (e?.sim_era ? ERAS.find((x) => x.id === e.sim_era)?.label || "" : "");
  const roster = parseRoster(selected).map((p, i) => ({ slot: SLOTS[i], name: p.PLAYER_NAME }));
  const goLogin = () => navigate("/login");

  // Board seçimi ve skorla arama (api/game/board/at-score): puan başına tek temsilci yerine o puandaki tüm kadrolar
  const [lookup, setLookup] = useState("");
  const [lookupEntries, setLookupEntries] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  useEffect(() => {
    const pct = lookup.trim() === "" ? null : Number(lookup);
    if (pct == null || !Number.isInteger(pct) || pct < 0 || pct > 100) { setLookupEntries(null); return undefined; }
    let alive = true;
    setLookupLoading(true);
    const tm = setTimeout(() => {
      fetch(`/api/game/board/at-score?pct=${pct}`)
        .then(r => r.json())
        .then(d => { if (alive) setLookupEntries(d.entries || []); })
        .catch(() => { if (alive) setLookupEntries([]); })
        .finally(() => { if (alive) setLookupLoading(false); });
    }, 300);
    return () => { alive = false; clearTimeout(tm); };
  }, [lookup]);

  const sharedSeo = (
    <SEO title={t("gm.on.seo_title")}
      description={t("gm.on.seo_desc")}
      path="/basketball/game/online" />
  );

  if (tab === "live") {
    if (!isLoggedIn) {
      return (
        <div className="h-full overflow-y-auto">{sharedSeo}
          <RoomGate sport="basketball" title={t("gm.on.gate_title")} onSignIn={goLogin} onAlt={() => setTab("board")} altLabel={t("gm.on.gate_alt")} />
        </div>
      );
    }
    return (
      <div className="h-full overflow-y-auto">{sharedSeo}
        <OnlineLive sport="basketball" sportLabel={sportLabel} tab={tab} onTab={setTab} state={queueState} elapsed={elapsed} queueSize={queueSize}
          opponent={opponent} me={user?.username || t("gm.on.you_name")} rulesLine={RULES} onFind={startQueue} onCancel={cancelQueue} onAccept={acceptMatch}
          notice={notice} signedIn={isLoggedIn} onSignIn={goLogin} />
      </div>
    );
  }

  const isFiltering = lookupEntries != null;
  return (
    <div className="h-full overflow-y-auto">{sharedSeo}
      <OnlineBoard sport="basketball" sportLabel={sportLabel} tab={tab} onTab={(k) => { setTab(k); setSelected(null); }}
        lookup={lookup} onLookup={(v) => { setLookup(v); setSelected(null); }}
        entries={isFiltering ? lookupEntries : (entries || [])} loading={entries === null || lookupLoading} isFiltering={isFiltering}
        selected={selected} onSelect={setSelected} eraLabel={eraLabel} roster={roster}
        onChallenge={isLoggedIn ? challengeBoard : goLogin} challenging={challenging}
        challengeLabel={!selected ? t("gm.on.pick_roster") : !isLoggedIn ? t("gm.on.signin_challenge") : t("gm.on.challenge")}
        blindNote={t("gm.on.blind")}
        notice={notice} />
    </div>
  );
}
