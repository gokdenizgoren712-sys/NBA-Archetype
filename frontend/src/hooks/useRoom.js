import { useCallback, useEffect, useRef, useState } from "react";
import { backoff, clearSession, wsUrl, RECONNECT_WINDOW_MS, HEARTBEAT_MS } from "../lib/rooms.js";

/** Bir odaya (kod + token) WebSocket bağlantısı. Sunucu-otoriter: yalnızca niyet gönderir, durum sunucudan gelir.
 *  Kopunca AYNI token ile 60 sn boyunca otomatik yeniden bağlanır. Dönen `msLeft` sunucunun gönderdiği süreden yerel geri sayım. */
export function useRoom(code, token) {
  const [room, setRoom] = useState(null);
  const [status, setStatus] = useState("connecting");   // connecting | open | reconnecting | closed
  const [error, setError] = useState(null);
  const [now, setNow] = useState(() => Date.now());
  const ws = useRef(null);

  useEffect(() => {
    if (!code || !token) return undefined;
    let off = false, attempt = 0, timer = null, lostAt = null;
    const open = () => {
      const sock = new WebSocket(wsUrl(code, token));
      ws.current = sock;
      sock.onopen = () => { attempt = 0; lostAt = null; setStatus("open"); };
      sock.onmessage = (ev) => {
        let m; try { m = JSON.parse(ev.data); } catch { return; }
        if (m.t === "state") { setRoom({ ...m.room, _at: Date.now() }); setError(null); }
        else if (m.t === "error") { setError(m); if (m.code === "bad_token" || m.code === "not_found") { off = true; clearSession(code); setStatus("closed"); } }
      };
      sock.onclose = (ev) => {
        if (off || ev.code === 1000 || ev.code === 4401 || ev.code === 4404 || ev.code === 4409) {
          if (!off) setStatus("closed");
          return;
        }
        lostAt = lostAt ?? Date.now();
        if (Date.now() - lostAt > RECONNECT_WINDOW_MS) { setStatus("closed"); return; }
        setStatus("reconnecting");
        timer = setTimeout(open, backoff(attempt++));
      };
    };
    open();
    const tick = setInterval(() => setNow(Date.now()), 250);
    const beat = setInterval(() => { if (ws.current?.readyState === 1) ws.current.send('{"t":"ping"}'); }, HEARTBEAT_MS);
    return () => { off = true; clearTimeout(timer); clearInterval(tick); clearInterval(beat); ws.current?.close(1000); };
  }, [code, token]);

  const send = useCallback((msg) => { if (ws.current?.readyState === 1) ws.current.send(JSON.stringify(msg)); }, []);
  const msLeft = room?.ms_left == null ? null : Math.max(0, room.ms_left - (now - room._at));
  return { room, status, error, send, msLeft };
}
