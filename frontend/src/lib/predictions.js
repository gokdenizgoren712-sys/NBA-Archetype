// Predictions — API istemcisi + saf biçim yardımcıları (node:test ile test edilir).
import { apiUrl } from "./apiOrigin.js";
import { errorTextNow } from "../i18n/apiError.js";

export const KINDS = [["mvp", "MVP Ladder"], ["all-star", "All-Star"], ["all-nba", "All-NBA"], ["awards", "Awards"]];

export async function getPrediction(kind) {
  const res = await fetch(apiUrl(`/api/predictions/${kind}`), { cache: "no-store" });
  if (!res.ok) throw new Error(`Could not load predictions (${res.status})`);
  return res.json();
}

/** Merdiven hareketi: + yükseldi, − düştü, 0 aynı, null (önceki yok) / yeni. */
export function moveLabel(item) {
  if (item.is_new) return { text: "NEW", tone: "new" };
  if (item.move == null) return { text: "–", tone: "flat" };
  if (item.move > 0) return { text: `▲ ${item.move}`, tone: "up" };
  if (item.move < 0) return { text: `▼ ${-item.move}`, tone: "down" };
  return { text: "–", tone: "flat" };
}

// ── Kullanıcı listeleri (B+C) ────────────────────────────────────────────────
const TOKEN_KEY = "nba_arch_token";   // AuthContext ile AYNI anahtar

export const LISTS = {
  mvp: { title: "MVP top 10", groups: { top: { label: "MVP ladder", size: 10 } } },
  "all-star": { title: "All-Star teams", groups: { East: { label: "East", size: 12 }, West: { label: "West", size: 12 } } },
  "all-nba": { title: "All-NBA teams", groups: { first: { label: "1st Team", size: 5 }, second: { label: "2nd Team", size: 5 }, third: { label: "3rd Team", size: 5 } } },
};
export const STARTERS = 5;   // All-Star: ilk 5 slot starter, kalan 7 yedek

export async function listReq(method, path, body) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  try { const t = localStorage.getItem(TOKEN_KEY); if (t) headers.Authorization = `Bearer ${t}`; } catch { /* özel mod */ }
  const res = await fetch(apiUrl(`/api/prediction-lists${path}`), { method, headers, cache: "no-store", body: body !== undefined ? JSON.stringify(body) : undefined });
  if (!res.ok) {
    let b; try { b = await res.json(); } catch { /* gövde yok */ }
    const e = new Error(typeof b?.detail === "string" ? errorTextNow(b) : `Request failed (${res.status})`); e.status = res.status; throw e;
  }
  return res.json();
}

export function emptyPayload(kind) {
  return Object.fromEntries(Object.entries(LISTS[kind].groups).map(([g, v]) => [g, Array(v.size).fill(null)]));
}

export function locate(payload, name) {
  for (const [g, row] of Object.entries(payload)) { const i = row.indexOf(name); if (i >= 0) return [g, i]; }
  return null;
}

/** Oyuncu bu gruba konabilir mi? (All-Star'da konferans eşleşmeli.) */
export function canPlace(kind, group, player) {
  return !(kind === "all-star" && player.conf && player.conf !== group);
}

/** `name`'i (group, idx) slotuna koyar. Başka slottaysa oradan alınır; hedef doluysa yer değiştirir. Saf: yeni nesne döner. */
export function placeAt(payload, group, idx, name) {
  const next = Object.fromEntries(Object.entries(payload).map(([g, r]) => [g, r.slice()]));
  const src = locate(next, name);
  const occ = next[group][idx];
  next[group][idx] = name;
  if (src) next[src[0]][src[1]] = src[0] === group && src[1] === idx ? name : occ ?? null;
  return next;
}

export function clearSlot(payload, group, idx) {
  const next = Object.fromEntries(Object.entries(payload).map(([g, r]) => [g, r.slice()]));
  next[group][idx] = null;
  return next;
}

/** İlk boş slot: [group, idx] (All-Star'da oyuncunun konferansı). */
export function firstEmpty(kind, payload, player) {
  for (const [g, row] of Object.entries(payload)) {
    if (!canPlace(kind, g, player)) continue;
    const i = row.indexOf(null);
    if (i >= 0) return [g, i];
  }
  return null;
}

export const filled = (payload) => Object.values(payload).reduce((n, r) => n + r.filter(Boolean).length, 0);

/** Havuz süzgeci: metin (aksan/harf duyarsız), pozisyon, arketip, takım. */
export function filterPool(players, { q = "", pos = "", arch = "", team = "" } = {}) {
  const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const nq = norm(q).trim();
  return players.filter((p) => (!nq || norm(p.name).includes(nq)) && (!pos || p.pos === pos) && (!arch || p.arch === arch) && (!team || p.team === team));
}

export const shareUrl = (origin, userId, kind) => `${origin}/basketball/game/predictions/list/${userId}/${kind}`;
