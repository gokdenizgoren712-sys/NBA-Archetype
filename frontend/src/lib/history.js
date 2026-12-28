// History bölümü (Elo, Scorigami, Margins, One of One) — /api/history/* istemcisi + saf yardımcılar.
// Saf yardımcılar node:test ile sınanır. Veri henüz türetilmediyse sunucu 503 history.no_data döner → boş durum.
import { apiUrl } from "./apiOrigin.js";
import { errorTextNow } from "../i18n/apiError.js";

export class HistoryError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code; }
  get noData() { return this.status === 503 && this.code === "history.no_data"; }
  /** Bu sezon için türetilmiş veri yok (F3: 404 history.season_not_found). */
  get noSeason() { return this.code === "history.season_not_found"; }
  /** Aranan oyuncu / hamle bulunamadı (F4 arama kutuları kendi mesajını gösterir). */
  get notFound() { return this.code === "history.player_not_found" || this.code === "history.move_not_found"; }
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
  seasons: () => get("/seasons"),   // türetilmiş sezon listeleri (f1..f4 + arketip)
  // F2: kazanma olasılığı tabanlı sayfalar
  wpModel: () => get("/wp/model"),
  worthWatching: (p) => get("/worth-watching", p),
  craziest: (p) => get("/craziest", p),
  heartbreak: (p) => get("/heartbreak", p),
  biggestShots: (p) => get("/biggest-shots", p),
  closers: (p) => get("/closers", p),
  closersArchetypes: (p) => get("/closers/archetypes", p),
  eloChampions: () => get("/elo/champions"),
  // F3: Lab (beşli / ikili / üçlü / on-off / arketip uyumu)
  lineups: (p) => get("/lineups", p),
  duos: (p) => get("/duos", p),
  trios: (p) => get("/trios", p),
  onOff: (p) => get("/on-off", p),
  closingLineups: (p) => get("/closing-lineups", p),
  archetypeFit: (p) => get("/archetype-fit", p),
  // F4: keşif (rekabet, dönüm noktası, intikam; asist ağı, imza hamleler, şut haritası, nemesis)
  rivalries: (p) => get("/rivalries", p),
  rivalry: (a, b, p) => get(`/rivalries/${encodeURIComponent(a)}/${encodeURIComponent(b)}`, p),
  milestonesWatch: (p) => get("/milestones/watch", p),
  milestonesAllTime: (p) => get("/milestones/alltime", p),
  revenge: (p) => get("/revenge", p),
  assistNetwork: (p) => get("/assist-network", p),
  assistArchetypes: (p) => get("/assist-network/archetypes", p),
  signatureMoves: (p) => get("/signature-moves", p),
  signatureLeaders: (p) => get("/signature-moves/leaders", p),
  signatureList: (p) => get("/signature-moves/list", p),
  shotMap: (p) => get("/shot-map", p),
  shotQuality: (p) => get("/shot-quality", p),
  shotQualityLeaders: (p) => get("/shot-quality/leaders", p),
  rapm: (p) => get("/rapm", p),
  nemesis: (p) => get("/nemesis", p),
  nemesisTeam: (team, p) => get(`/nemesis/team/${encodeURIComponent(team)}`, p),
  // F5: özel günler, Time Machine, Free Throw Lab
  holidays: () => get("/holidays"),
  holidayGames: (h, p) => get(`/holidays/${encodeURIComponent(h)}`, p),
  holidayRecords: (h, p) => get(`/holidays/${encodeURIComponent(h)}/records`, p),
  tmTeam: (spec, p) => get("/time-machine/team", { team: spec, ...p }),
  tmMatchup: (a, b, p) => get("/time-machine/matchup", { a, b, ...p }),
  freeThrows: (p) => get("/free-throws", p),
  freeThrowsLeague: (p) => get("/free-throws/league", p),
  freeThrowLeaders: (p) => get("/free-throws/leaders", p),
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

// ── F2/F3 yardımcıları ───────────────────────────────────────────────────────

/** Periyotta kalan saniye → "3:42" (10 sn altında "0:07"). Geçersizse "—". */
export function clockLabel(secs) {
  if (typeof secs !== "number" || !Number.isFinite(secs) || secs < 0) return "—";
  const s = Math.floor(secs);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Periyot etiketi: 1-4 → "Q1".., 5 → "OT", 6+ → "2OT".. */
export function periodLabel(p) {
  const n = Number(p);
  if (!Number.isInteger(n) || n < 1) return "—";
  return n <= 4 ? `Q${n}` : n === 5 ? "OT" : `${n - 4}OT`;
}

/** Kazanma olasılığı farkı (0-1 kesir) → yüzde puanı, 1 ondalık; geçersizse null. */
export function wpPts(frac) {
  return typeof frac === "number" && Number.isFinite(frac) ? Math.round(frac * 1000) / 10 : null;
}

/** İşaretli sayı metni: +3.2 / −1.0 / 0.0 (gerçek eksi işareti). Sayı değilse "—". */
export function signed(n, digits = 1) {
  if (typeof n !== "number" || !Number.isFinite(n)) return "—";
  const v = n.toFixed(digits);
  return n > 0 ? `+${v}` : n < 0 ? `\u2212${v.replace("-", "")}` : v;
}

/** "A | B | C" (beşli/ikili adı) → ["A","B","C"]; boş değerde []. */
export function splitNames(s) {
  return typeof s === "string" && s.trim() ? s.split("|").map((x) => x.trim()).filter(Boolean) : [];
}

/** Arketip anahtarı "A|B|C" → "A + B + C". */
export function archKey(k) {
  return typeof k === "string" ? k.split("|").map((x) => x.trim()).filter(Boolean).join(" + ") : "";
}

/** coverage {used, games} → 0-1 oranı (yoksa/0 oyunsa null). */
export function coverageShare(c) {
  return c && c.games > 0 ? Math.min(1, c.used / c.games) : null;
}

// ── F4 yardımcıları: şut haritası geometrisi ve renkler ──────────────────────

/** Sivri uçlu altıgenin köşe noktaları ("x,y x,y …"). size = merkezden köşeye mesafe. */
export function hexPoints(cx, cy, size) {
  const pts = [];
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 180) * (60 * i - 30);
    pts.push(`${(cx + size * Math.cos(a)).toFixed(1)},${(cy + size * Math.sin(a)).toFixed(1)}`);
  }
  return pts.join(" ");
}

/** İsabet farkı (oyuncu − lig, kesir) → renk: negatif kırmızı, pozitif yeşil, ±0.15'te tam doygun. Bilinmeyen: nötr gri. */
export function diffColor(diff) {
  if (typeof diff !== "number" || !Number.isFinite(diff)) return "rgba(150,150,150,.55)";
  const a = (0.3 + 0.7 * Math.min(1, Math.abs(diff) / 0.15)).toFixed(2);
  return diff < 0 ? `rgba(248,113,113,${a})` : `rgba(74,222,128,${a})`;
}

/** PoE/RAPM gibi tahminlerin belirsizliği: |değer| < 2·SE ise "gürültü içinde" (kesin farkmış gibi sunma). */
export function withinNoise(value, se) {
  if (typeof value !== "number" || typeof se !== "number" || !Number.isFinite(value) || !Number.isFinite(se) || se <= 0) return false;
  return Math.abs(value) < 2 * se;
}

/** Şut başına sayı farkı (xpts_diff) rengi; az atışlı kutular soluk (1 atışta ±1.9 normal, güven = min(1, fga/FADE_FGA)). */
export const XPTS_FADE_FGA = 8;
export function xptsColor(diff, fga) {
  if (typeof diff !== "number" || !Number.isFinite(diff)) return "rgba(150,150,150,.35)";
  const conf = Math.min(1, Math.max(0, (fga || 0) / XPTS_FADE_FGA));
  const a = ((0.15 + 0.85 * Math.min(1, Math.abs(diff) / 0.5)) * (0.25 + 0.75 * conf)).toFixed(2);
  return diff < 0 ? `rgba(248,113,113,${a})` : `rgba(74,222,128,${a})`;
}

/** Atış sayısı → altıgen yarıçap çarpanı (0.45..1; sqrt ölçek). */
export function hexScale(fga, max) {
  if (!(fga > 0) || !(max > 0)) return 0.45;
  return 0.45 + 0.55 * Math.sqrt(Math.min(1, fga / max));
}

/** Paylaşım (0-1) → ısı haritası hücre rengi (vurgu rengi, 0..1 doygunluk). */
export function shareColor(share) {
  if (typeof share !== "number" || !(share > 0)) return "transparent";
  return `rgba(255,177,27,${(0.12 + 0.78 * Math.min(1, share / 0.5)).toFixed(2)})`;
}

/** Şut haritası görünüm kutusu (1/10 ft): pota (0,0), y yukarı doğru; x ∈ [-250,250], y ∈ [-60,420]. */
export const COURT_VIEW = { x: -250, y: -420, w: 500, h: 480 };

/** Yarı saha çizgileri (y ekseni çevrilmiş grup içinde çizilir): boya, serbest atış, kısıtlı alan, üç sayı çizgisi. */
export const COURT_PATHS = [
  "M-250,-47.5H250",                                   // taban çizgisi
  "M-80,-47.5V142.5H80V-47.5",                         // boya
  "M-60,142.5A60,60 0 0 0 60,142.5",                   // serbest atış çemberi (alt yarı)
  "M-40,0A40,40 0 0 1 40,0",                           // kısıtlı alan
  "M-30,-40H30",                                       // tahta
  "M-220,-47.5V87.5A237.5,237.5 0 0 0 220,87.5V-47.5", // üç sayı çizgisi
];

// ── F5 yardımcıları ──────────────────────────────────────────────────────────

/** Takım + sezon → "CHI:1995-96"; geçersizse null. */
export function teamSeasonSpec(team, season) {
  const t = String(team || "").trim().toUpperCase(), s = String(season || "").trim();
  return /^[A-Z]{2,4}$/.test(t) && /^\d{4}-\d{2}$/.test(s) ? `${t}:${s}` : null;
}

/** Serbest atış sırası: "2of3" → {kind:"seq", n:2, of:3}; "technical"/"other" → {kind}. */
export function tripParts(trip) {
  const m = /^(\d)of(\d)$/.exec(String(trip));
  if (m) return { kind: "seq", n: Number(m[1]), of: Number(m[2]) };
  return { kind: trip === "technical" ? "technical" : "other" };
}

/** İsabet farkı (kesir) → yüzde puanı (1 ondalık); iki taraf da sayı değilse null. */
export function pctDiff(a, b) {
  return typeof a === "number" && typeof b === "number" ? Math.round((a - b) * 1000) / 10 : null;
}

/** /seasons yanıtından bir kaynağın listesi, yeniden eskiye; kaynak boş/yoksa null (çağıran varsayılana düşer). */
export function pickSeasons(data, source) {
  const list = data && Array.isArray(data[source]) ? data[source].filter((x) => typeof x === "string" && x) : [];
  return list.length ? [...list].sort().reverse() : null;
}

/** RAPM: eksik kapsamlı sezonlarda (kullanılan maç < %90) not argümanları; alanlar yoksa null. */
export function gamesNoteArgs(fit) {
  const total = fit?.schedule_games, pct = fit?.used_pct;
  if (typeof total !== "number" || typeof pct !== "number" || !(total > 0) || pct >= 90) return null;
  return { used: typeof fit.used_games === "number" ? fit.used_games : Math.round((total * pct) / 100), total };
}
