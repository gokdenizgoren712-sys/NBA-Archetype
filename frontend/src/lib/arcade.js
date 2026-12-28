// Arcade (günlük oyunlar) — API istemcisi, misafir localStorage kaydı, paylaşım metni.
// Saf yardımcılar node:test ile test edilir; fetch/localStorage çağrıları yalnızca çalışma anında.
import { apiUrl } from "./apiOrigin.js";
import { errorTextNow } from "../i18n/apiError.js";

const TOKEN_KEY = "nba_arch_token";   // AuthContext ile AYNI anahtar
const LS = "pa_arcade_v1";
export const SITE = "primaryarch.net";

export class ArcadeError extends Error {
  constructor(status, detail) { super(detail || `Request failed (${status})`); this.status = status; }
}

export async function arcadeReq(method, path, { params, body } = {}) {
  const clean = Object.fromEntries(Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== ""));
  const q = new URLSearchParams(clean).toString();
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  try { const t = localStorage.getItem(TOKEN_KEY); if (t) headers.Authorization = `Bearer ${t}`; } catch { /* özel mod */ }
  const res = await fetch(apiUrl(`/api/arcade${path}${q ? `?${q}` : ""}`), {
    method, headers, cache: "no-store", body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let b; try { b = await res.json(); } catch { /* gövde yok */ }
    throw new ArcadeError(res.status, errorTextNow(b));
  }
  return res.json();
}

/** Rastgele alıştırma/endless tohumu: 6-24 küçük harf+rakam (sunucu regex'i). */
export function newSeed(len = 10) {
  const a = "abcdefghijklmnopqrstuvwxyz0123456789";
  let s = "";
  for (let i = 0; i < len; i++) s += a[Math.floor(Math.random() * a.length)];
  return s;
}

/** Europe/Istanbul takvim günü (YYYY-MM-DD) — sunucunun gün anahtarıyla aynı. */
export function istanbulToday(now = new Date()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Istanbul", year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

// ── Misafir kaydı: oynandı mı, seri, son sonuç ──────────────────────────────
function readAll(store) {
  try { return JSON.parse((store || localStorage).getItem(LS) || "{}"); } catch { return {}; }
}
export function readGame(game, store) { return readAll(store)[game] || { streak: 0, best: 0, last: null }; }

function dayBefore(day) {
  const d = new Date(`${day}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
}
/** Günlük sonuç kaydeder: ardışık gün seriyi uzatır, atlanan gün sıfırlar. `last` = {day, score, results}. */
export function recordDaily(game, last, store) {
  const all = readAll(store);
  const g = all[game] || { streak: 0, best: 0, last: null };
  if (g.last?.day === last.day) return g;                       // aynı gün ikinci yazım yok
  g.streak = g.last?.day === dayBefore(last.day) ? g.streak + 1 : 1;
  g.best = Math.max(g.best || 0, last.score);
  g.last = last;
  all[game] = g;
  try { (store || localStorage).setItem(LS, JSON.stringify(all)); } catch { /* dolu/kapalı */ }
  return g;
}
export function playedToday(game, today, store) { const g = readGame(game, store); return g.last?.day === today ? g.last : null; }

// ── Paylaşım: emoji ızgarası, spoiler yok ───────────────────────────────────
// name / line: çevrilmiş başlık (yoksa İngilizce varsayılan) — metin çağıran tarafta dile göre verilir.
export function hlShareText(score, total, results, name = "Higher/Lower") {
  const grid = (results || []).map((r) => (r ? "🟩" : "🟥")).join("");
  return `${name} ${score}/${total} ${grid}\n${SITE}/basketball/game/higher-lower`;
}
export function hlEndlessShareText(score, line = `Higher/Lower · streak of ${score} 🔥`) {
  return `${line}\n${SITE}/basketball/game/higher-lower`;
}
/** navigator.share (mobil) → panoya kopyala. Dönüş: "shared" | "copied" | "failed". */
export async function shareText(text, nav = typeof navigator !== "undefined" ? navigator : null) {
  try {
    if (nav?.share && /Mobi|Android|iPhone|iPad/i.test(nav.userAgent || "")) { await nav.share({ text }); return "shared"; }
    await nav.clipboard.writeText(text);
    return "copied";
  } catch { return "failed"; }
}
