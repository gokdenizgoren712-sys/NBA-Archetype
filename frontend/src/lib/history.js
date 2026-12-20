// History bölümü (Elo, Scorigami, Margins, One of One) — /api/history/* istemcisi + saf yardımcılar.
// Saf yardımcılar node:test ile sınanır. Veri henüz türetilmediyse sunucu 503 history.no_data döner → boş durum.
import { apiUrl } from "./apiOrigin.js";
import { errorTextNow } from "../i18n/apiError.js";

export class HistoryError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code; }
  get noData() { return this.status === 503 && this.code === "history.no_data"; }
}

async function get(path, params = {}) {
  const clean = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""));
  const q = new URLSearchParams(clean).toString();
  const res = await fetch(apiUrl(`/api/history${path}${q ? `?${q}` : ""}`), { cache: "no-store" });
  if (!res.ok) {
    let b; try { b = await res.json(); } catch { /* gövde yok */ }
    throw new HistoryError(res.status, b?.code, errorTextNow(b) || `Request failed (${res.status})`);
  }
  return res.json();
}

export const history = {
  eloLeaderboard: (kind = "peak", limit = 25) => get("/elo/leaderboard", { kind, limit }),
  eloCurrent: (limit = 40) => get("/elo/current", { limit }),
  eloTeam: (fr) => get(`/elo/team/${encodeURIComponent(fr)}`),
  scorigami: (p) => get("/scorigami", p),
  scorigamiLookup: (winner, loser) => get("/scorigami/lookup", { winner, loser }),
  margins: (p) => get("/margins", p),
  oneOfOne: (p) => get("/one-of-one", p),
};

/** İki scorigami yanıtını (tümü + yalnız-bir-kez) (kazanan,kaybeden) anahtarında birleştirir. */
export function mergePairs(...lists) {
  const m = new Map();
  for (const l of lists) for (const p of l || []) m.set(`${p.winner}-${p.loser}`, p);
  return [...m.values()];
}

/** Izgara sınırları: kaybeden (x) ve kazanan (y) skor aralığı. Boşsa null. */
export function gridBounds(pairs) {
  if (!pairs.length) return null;
  let minL = Infinity, maxL = -Infinity, minW = Infinity, maxW = -Infinity;
  for (const p of pairs) {
    if (p.loser < minL) minL = p.loser; if (p.loser > maxL) maxL = p.loser;
    if (p.winner < minW) minW = p.winner; if (p.winner > maxW) maxW = p.winner;
  }
  return { minL, maxL, minW, maxW, cols: maxL - minL + 1, rows: maxW - minW + 1 };
}

/** Hücre rengi için 0..1 yoğunluk (log ölçek: 1 → düşük, max → 1). */
export function heat(count, max) {
  if (!count || count < 1 || !max || max < 2) return count >= 1 ? 0.25 : 0;
  return 0.25 + 0.75 * (Math.log(count) / Math.log(max));
}

/** Piksel konumu → hücre ({winner, loser}); ızgara dışı ise null. y yukarı doğru artan kazanan skoru. */
export function cellAt(b, x, y, width, height) {
  if (!b || width <= 0 || height <= 0) return null;
  const col = Math.floor((x / width) * b.cols), row = Math.floor((y / height) * b.rows);
  if (col < 0 || row < 0 || col >= b.cols || row >= b.rows) return null;
  return { loser: b.minL + col, winner: b.maxW - row };
}

/** Elo serisi için x/y ölçekleri (SVG koordinatı). pad: {l,r,t,b}. */
export function lineScale(values, w, h, pad = { l: 44, r: 12, t: 12, b: 26 }) {
  const lo = Math.floor((Math.min(...values) - 20) / 50) * 50, hi = Math.ceil((Math.max(...values) + 20) / 50) * 50;
  const n = values.length;
  const x = (i) => pad.l + (n <= 1 ? (w - pad.l - pad.r) / 2 : (i / (n - 1)) * (w - pad.l - pad.r));
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo || 1)) * (h - pad.t - pad.b);
  return { x, y, lo, hi, pad };
}

export const polyline = (values, sc) => values.map((v, i) => `${i ? "L" : "M"}${sc.x(i).toFixed(1)} ${sc.y(v).toFixed(1)}`).join(" ");

/** Fark histogramı: 1..cap, cap+ kovaya toplanır. */
export function bucketMargins(hist, cap = 40) {
  const out = []; let tail = 0;
  for (const h of hist || []) { if (h.margin <= cap) out.push({ margin: h.margin, games: h.games }); else tail += h.games; }
  if (tail) out.push({ margin: cap + 1, games: tail, tail: true });
  return out;
}

/** Çizgi "41-7-3" → ["41","7","3"] (PTS-REB-AST). */
export const splitLine = (line) => String(line || "").split("-");
