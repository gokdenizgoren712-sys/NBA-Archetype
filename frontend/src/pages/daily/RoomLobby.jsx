import { useEffect, useState } from "react";
import { useRoom } from "../../hooks/useRoom";
import { NICK_KEY, clearSession, codeFromSearch, createRoom, inviteUrl, joinRoom, loadSession, roomCode, saveSession } from "../../lib/rooms";
import { shareText } from "../../lib/arcade";
import "./arcade.css";

const readNick = () => { try { return localStorage.getItem(NICK_KEY) || ""; } catch { return ""; } };
const writeNick = (n) => { try { localStorage.setItem(NICK_KEY, n); } catch { /* özel mod */ } };

/** Oda kapısı + lobi. Oyun başlayınca `children({ room, send, msLeft })` çizilir (M1-M4 oyun arayüzleri).
 *  game: sunucudaki oda oyunu adı, path: oyunun sayfa yolu (davet bağlantısı için). */
export default function RoomLobby({ game, title, path, children, lobbyExtra, startReady, hideReady = false }) {
  const [code, setCode] = useState(() => codeFromSearch(globalThis.location?.search));
  const [session, setSession] = useState(() => { const c = codeFromSearch(globalThis.location?.search); return c ? loadSession(c) : null; });
  const [nick, setNick] = useState(readNick);
  const [entry, setEntry] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");

  async function enter(promise) {
    setBusy(true); setErr("");
    try {
      const r = await promise;
      writeNick(nick.trim());
      saveSession(r.code, r.token, r.you);
      setCode(r.code); setSession({ token: r.token, you: r.you });
      const u = new URL(globalThis.location.href); u.searchParams.set("room", r.code); globalThis.history.replaceState(null, "", u);
    } catch (e) { setErr(e.message); }
    finally { setBusy(false); }
  }

  if (!code || !session) {
    return (
      <section className="ax-result rl-gate" aria-label={`${title} multiplayer`}>
        <p className="ax-eyebrow">Multiplayer</p>
        <h2>{title}</h2>
        <label className="rl-field">Nickname
          <input value={nick} maxLength={16} placeholder="Guest" onChange={(e) => setNick(e.target.value)} autoComplete="nickname" />
        </label>
        {code && !session ? (
          <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={() => enter(joinRoom(code, nick))}>Join room {code}</button></div>
        ) : (
          <>
            <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={() => enter(createRoom(game, nick))}>Create a room</button></div>
            <p className="ax-note">or join with a code</p>
            <div className="rl-join">
              <input value={entry} maxLength={5} placeholder="ABCDE" aria-label="Room code" onChange={(e) => setEntry(roomCode(e.target.value))} />
              <button type="button" className="ax-btn ghost" disabled={busy || entry.length !== 5} onClick={() => enter(joinRoom(entry, nick))}>Join</button>
            </div>
          </>
        )}
        {err && <p className="ax-note" role="alert">{err}</p>}
      </section>
    );
  }

  return <Room key={code} code={code} session={session} game={game} title={title} path={path} toast={toast} setToast={setToast} lobbyExtra={lobbyExtra} startReady={startReady} hideReady={hideReady}
    onLeft={() => { clearSession(code); setSession(null); setCode(""); const u = new URL(globalThis.location.href); u.searchParams.delete("room"); globalThis.history.replaceState(null, "", u); }}>{children}</Room>;
}

function Room({ code, session, title, path, toast, setToast, onLeft, children, lobbyExtra, startReady, hideReady }) {
  const { room, status, error, send, msLeft } = useRoom(code, session.token);
  useEffect(() => { if (status === "closed") onLeft(); }, [status]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!room) return <p className="ax-note" aria-live="polite">{status === "reconnecting" ? "Reconnecting…" : "Joining room…"}</p>;
  if (room.state !== "lobby") {
    return (
      <>
        {status === "reconnecting" && <p className="rl-banner" role="status">You're offline — reconnecting to the room…</p>}
        {error && <p className="ax-note" role="alert">{error.message}</p>}
        {children?.({ room, send, msLeft })}
      </>
    );
  }
  const me = room.players.find((p) => p.pid === room.you);
  const others = room.players.filter((p) => !p.host);
  const everyoneReady = others.every((p) => p.ready || !p.connected);
  const canStart = room.is_host && room.players.filter((p) => p.connected).length >= room.min_players && everyoneReady && (!startReady || startReady(room));
  async function copy() {
    const r = await shareText(inviteUrl(path, code));
    setToast(r === "copied" ? "Invite link copied" : r === "shared" ? "Shared" : "Could not copy — select the link manually");
    setTimeout(() => setToast(""), 2500);
  }
  return (
    <section className="ax-result rl-lobby" aria-label={`${title} lobby`}>
      {status === "reconnecting" && <p className="rl-banner" role="status">You're offline — reconnecting to the room…</p>}
      <p className="ax-eyebrow">{title} · lobby</p>
      <div className="rl-code" aria-label="Room code">{code}</div>
      <button type="button" className="ax-btn ghost" onClick={copy}>Copy invite link</button>
      <p className="ax-note" aria-live="polite">{toast}</p>
      <ul className="rl-players" aria-label="Players">
        {room.players.map((p) => (
          <li key={p.pid} className={p.connected ? "" : "off"}>
            <strong>{p.name}{p.pid === room.you ? " (you)" : ""}</strong>
            <span>{p.host ? "Host" : p.ready ? "Ready ✓" : "Not ready"}{p.connected ? "" : " · offline, reconnecting…"}</span>
          </li>
        ))}
        {Array.from({ length: Math.max(0, room.max_players - room.players.length) }, (_, i) => <li key={`e${i}`} className="empty"><span>Waiting for player…</span></li>)}
      </ul>
      {lobbyExtra?.({ room, send, me })}
      {!room.available && <p className="ax-note">This game is coming soon — rooms open when it launches.</p>}
      {error && <p className="ax-note" role="alert">{error.message}</p>}
      <div className="ax-actions">
        {!room.is_host && !hideReady && <button type="button" className="ax-btn" aria-pressed={!!me?.ready} onClick={() => send({ t: "ready", v: !me?.ready })}>{me?.ready ? "Not ready" : "Ready"}</button>}
        {room.is_host && <button type="button" className="ax-btn" disabled={!canStart || !room.available} onClick={() => send({ t: "start" })}>Start game</button>}
        <button type="button" className="ax-btn ghost" onClick={() => { send({ t: "leave" }); onLeft(); }}>Leave</button>
      </div>
      <p className="ax-note">{room.is_host ? (room.min_players === room.max_players ? `Needs exactly ${room.min_players} players, everyone ready.` : `Needs ${room.min_players}–${room.max_players} players, everyone ready.`) : "The host starts the game when everyone is ready."}</p>
    </section>
  );
}
