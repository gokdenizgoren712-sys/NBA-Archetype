// Çok oyunculu odalar (M0) — REST/WebSocket yardımcıları. Saf kısımlar node:test ile test edilir.
import { socketUrl } from "./apiOrigin.js";
import { arcadeReq } from "./arcade.js";

const LS = "pa_room_v1";
export const NICK_KEY = "pa_room_nick";
export const RECONNECT_WINDOW_MS = 180000;   // sunucu yeniden başlatması (deploy) sonrası odanın geri gelmesi için pay
export const HEARTBEAT_MS = 5000;             // sunucu sessiz bağlantıyı ~15 sn sonra "offline" gösterir

export const roomCode = (raw) => String(raw || "").trim().toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 5);

/** Davet bağlantısı: aynı oyun sayfası + ?room=KOD. */
export function inviteUrl(path, code, origin = globalThis.location?.origin || "") {
  return `${origin}${path}?room=${encodeURIComponent(code)}`;
}

/** Sayfa adresinden ?room= kodu. */
export function codeFromSearch(search) {
  try { return roomCode(new URLSearchParams(search).get("room")); } catch { return ""; }
}

export function saveSession(code, token, you) {
  try { localStorage.setItem(`${LS}_${code}`, JSON.stringify({ token, you, at: Date.now() })); } catch { /* özel mod */ }
}
export function loadSession(code) {
  try { return JSON.parse(localStorage.getItem(`${LS}_${code}`) || "null"); } catch { return null; }
}
export function clearSession(code) {
  try { localStorage.removeItem(`${LS}_${code}`); } catch { /* özel mod */ }
}

/** Yeniden bağlanma gecikmesi: 0.5 s'den başlar, 5 s'ye kadar katlanır. */
export const backoff = (attempt) => Math.min(5000, 500 * 2 ** Math.max(0, attempt));

export const createRoom = (game, nickname) => arcadeReq("POST", "/rooms", { body: { game, nickname } });
export const joinRoom = (code, nickname) => arcadeReq("POST", `/rooms/${code}/join`, { body: { nickname } });
export const roomInfo = (code) => arcadeReq("GET", `/rooms/${code}`);
export const wsUrl = (code, token) => socketUrl(`/api/arcade/ws/${code}?token=${encodeURIComponent(token)}`);
