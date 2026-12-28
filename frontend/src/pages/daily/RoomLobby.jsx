import { useEffect, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { useRoom } from "../../hooks/useRoom";
import { errorText } from "../../i18n/apiError";
import { NICK_KEY, clearSession, codeFromSearch, createRoom, inviteUrl, joinRoom, loadSession, roomCode, saveSession } from "../../lib/rooms";
import { shareText } from "../../lib/arcade";
import "./arcade.css";

const readNick = () => { try { return localStorage.getItem(NICK_KEY) || ""; } catch { return ""; } };
const writeNick = (n) => { try { localStorage.setItem(NICK_KEY, n); } catch { /* özel mod */ } };

/** Oda kapısı + lobi. Oyun başlayınca `children({ room, send, msLeft })` çizilir (M1-M4 oyun arayüzleri).
 *  game: sunucudaki oda oyunu adı, path: oyunun sayfa yolu (davet bağlantısı için). */
export default function RoomLobby({ game, title, path, children, lobbyExtra, startReady, hideReady = false }) {
  const { t } = useLang();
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
      <section className="ax-result rl-gate" aria-label={t("gm.rl.aria_mp", { title })}>
        <p className="ax-eyebrow">{t("gm.rl.multiplayer")}</p>
        <h2>{title}</h2>
        <label className="rl-field">{t("gm.rl.nick")}
          <input value={nick} maxLength={16} placeholder={t("gm.rl.guest")} onChange={(e) => setNick(e.target.value)} autoComplete="nickname" />
        </label>
        {code && !session ? (
          <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={() => enter(joinRoom(code, nick))}>{t("gm.rl.join_room", { code })}</button></div>
        ) : (
          <>
            <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy} onClick={() => enter(createRoom(game, nick))}>{t("gm.rl.create")}</button></div>
            <p className="ax-note">{t("gm.rl.or_code")}</p>
            <div className="rl-join">
              <input value={entry} maxLength={5} placeholder="ABCDE" aria-label={t("gm.rl.code_aria")} onChange={(e) => setEntry(roomCode(e.target.value))} />
              <button type="button" className="ax-btn ghost" disabled={busy || entry.length !== 5} onClick={() => enter(joinRoom(entry, nick))}>{t("gm.rl.join")}</button>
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
  const { t } = useLang();
  const { room, status, error, send, msLeft } = useRoom(code, session.token);
  useEffect(() => { if (status === "closed") onLeft(); }, [status]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!room) return <p className="ax-note" aria-live="polite">{status === "reconnecting" ? t("gm.rl.reconnecting") : t("gm.rl.joining")}</p>;
  if (room.state !== "lobby") {
    return (
      <>
        {status === "reconnecting" && <p className="rl-banner" role="status">{t("gm.rl.offline")}</p>}
        {error && <p className="ax-note" role="alert">{errorText(t, { code: error.ecode, params: error.params, detail: error.message })}</p>}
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
    setToast(r === "copied" ? t("gm.rl.invite_copied") : r === "shared" ? t("gm.shared") : t("gm.rl.link_fail"));
    setTimeout(() => setToast(""), 2500);
  }
  return (
    <section className="ax-result rl-lobby" aria-label={t("gm.rl.lobby_aria", { title })}>
      {status === "reconnecting" && <p className="rl-banner" role="status">{t("gm.rl.offline")}</p>}
      <p className="ax-eyebrow">{t("gm.rl.lobby", { title })}</p>
      <div className="rl-code" aria-label={t("gm.rl.code_aria")}>{code}</div>
      <button type="button" className="ax-btn ghost" onClick={copy}>{t("gm.rl.copy_invite")}</button>
      <p className="ax-note" aria-live="polite">{toast}</p>
      <ul className="rl-players" aria-label={t("gm.rl.players")}>
        {room.players.map((p) => (
          <li key={p.pid} className={p.connected ? "" : "off"}>
            <strong>{p.name}{p.pid === room.you ? t("gm.race.you") : ""}</strong>
            <span>{p.host ? t("gm.rl.host") : p.ready ? t("gm.rl.ready") : t("gm.rl.not_ready")}{p.connected ? "" : t("gm.rl.off_reconnect")}</span>
          </li>
        ))}
        {Array.from({ length: Math.max(0, room.max_players - room.players.length) }, (_, i) => <li key={`e${i}`} className="empty"><span>{t("gm.rl.waiting")}</span></li>)}
      </ul>
      {lobbyExtra?.({ room, send, me })}
      {!room.available && <p className="ax-note">{t("gm.rl.soon")}</p>}
      {error && <p className="ax-note" role="alert">{errorText(t, { code: error.ecode, params: error.params, detail: error.message })}</p>}
      <div className="ax-actions">
        {!room.is_host && !hideReady && <button type="button" className="ax-btn" aria-pressed={!!me?.ready} onClick={() => send({ t: "ready", v: !me?.ready })}>{me?.ready ? t("gm.rl.not_ready") : t("gm.rl.ready_btn")}</button>}
        {room.is_host && <button type="button" className="ax-btn" disabled={!canStart || !room.available} onClick={() => send({ t: "start" })}>{t("gm.rl.start")}</button>}
        <button type="button" className="ax-btn ghost" onClick={() => { send({ t: "leave" }); onLeft(); }}>{t("gm.rl.leave")}</button>
      </div>
      <p className="ax-note">{room.is_host ? t("gm.rl.needs", { a: room.min_players, b: room.max_players }) : t("gm.rl.host_starts")}</p>
    </section>
  );
}
