// Eşlik uygulamaları için "sitede giriş → uygulamaya dön" akışının saf yardımcıları (/app-auth).
// RankIt'in kendi yolu (/rankit/mobile-auth) bundan bağımsızdır ve değişmez.

export const APP_AUTH_PATH = "/app-auth";
export const APP_RX = /^[a-z][a-z0-9_-]{1,31}$/;          // api/companion.py _APP_RX ile aynı
export const CHALLENGE_RX = /^[A-Za-z0-9_-]{43}$/;          // base64url(SHA-256), 43 karakter
export const PENDING_KEY = "pa_app_auth_pending";
const PENDING_TTL_MS = 60 * 60 * 1000;                      // e-postadaki şifre sıfırlama bağlantısı için 1 saat

/** URL parametreleri → { ok, app, challenge } ya da { ok:false, reason }. Adres/scheme ASLA URL'den okunmaz. */
export function parseAppAuth(search) {
  const p = search instanceof URLSearchParams ? search : new URLSearchParams(search || "");
  const app = (p.get("app") || "").trim().toLowerCase();
  const challenge = p.get("challenge") || "";
  if (!APP_RX.test(app) || !CHALLENGE_RX.test(challenge)) return { ok: false, reason: "link" };
  return { ok: true, app, challenge };
}

/** Giriş/kayıt sonrası dönülecek site içi yol (app + challenge korunur). */
export function appAuthBackPath(app, challenge) {
  return `${APP_AUTH_PATH}?app=${encodeURIComponent(app)}&challenge=${encodeURIComponent(challenge)}`;
}

/** Yalnız sunucunun verdiği deep_link kabul edilir ve yine de güvenli bir uygulama scheme'i olmalı (web/script scheme'leri reddedilir). */
export function safeDeepLink(link) {
  if (typeof link !== "string" || link.length > 512) return null;
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f\s]/.test(link)) return null;
  const m = link.match(/^([a-z][a-z0-9+.-]{1,31}):\/\/auth\?code=[A-Za-z0-9_-]{16,128}$/);
  if (!m) return null;
  if (["http", "https", "javascript", "data", "file", "blob", "vbscript", "about", "ws", "wss", "ftp"].includes(m[1])) return null;
  return link;
}

/** Şifre sıfırlama e-postası başka sekmede açılabilir: bekleyen yolu localStorage'a yaz (1 saat). */
export function pendingSet(path, storage = globalThis.localStorage, now = Date.now()) {
  try { storage.setItem(PENDING_KEY, JSON.stringify({ path, at: now })); } catch { /* özel mod */ }
}
/** Bekleyen yolu oku ve sil; süresi dolmuş ya da /app-auth dışı ise null. */
export function pendingTake(storage = globalThis.localStorage, now = Date.now()) {
  try {
    const raw = storage.getItem(PENDING_KEY);
    if (!raw) return null;
    storage.removeItem(PENDING_KEY);
    const { path, at } = JSON.parse(raw);
    if (typeof path !== "string" || now - at > PENDING_TTL_MS) return null;
    const url = new URL(path, "https://x.invalid");
    if (url.origin !== "https://x.invalid" || url.pathname !== APP_AUTH_PATH || !path.startsWith(`${APP_AUTH_PATH}?`)) return null;
    const parsed = parseAppAuth(url.search);
    return parsed.ok ? appAuthBackPath(parsed.app, parsed.challenge) : null;
  } catch { return null; }
}
export function pendingClear(storage = globalThis.localStorage) {
  try { storage.removeItem(PENDING_KEY); } catch { /* yok say */ }
}
