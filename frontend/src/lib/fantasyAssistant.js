// Fantasy Assistant (gerçek lig chatbot'u) — /api/fantasy-assistant istemcisi + saf yardımcılar.
// Saf yardımcılar node:test ile test edilir; fetch/localStorage yalnızca çalışma anında.
import { apiUrl } from "./apiOrigin.js";
import { DICTS } from "../i18n/index.js";
import { detectLang, translate, translatePlural } from "../i18n/core.js";
import { errorTextNow } from "../i18n/apiError.js";

// Saf yardımcılar `t`/`tp` alabilir (çağıran useLang'dan verir); verilmezse İngilizce (testler ve dil bilmeyen çağıranlar).
const enT = (key, vars) => translate(DICTS, "en", key, vars);
const enTp = (key, n, vars) => translatePlural(DICTS, "en", key, n, vars);
/** Dil bağlamı olmayan yerler (req içindeki hata metni) için o anki dil: kayıtlı seçim > tarayıcı > EN. */
function nowLang() {
  let stored = null;
  try { stored = localStorage.getItem("nba_lang"); } catch { /* özel mod / node */ }
  return detectLang(stored, typeof navigator !== "undefined" ? navigator.language : "");
}
const nowT = () => { const l = nowLang(); return (key, vars) => translate(DICTS, l, key, vars); };

const TOKEN_KEY = "nba_arch_token";   // AuthContext ile AYNI anahtar
export const HISTORY_LIMIT = 6;       // sunucuyla aynı: sohbet geçmişinden son N mesaj
export const MAX_IMAGE_MB = 5;

export class AssistantError extends Error {
  constructor(status, message, code) { super(message); this.status = status; this.code = code || null; }
}

/** Sunucu `detail` değeri: 429'da {code, message}, diğerlerinde metin. */
export function parseDetail(status, detail, t = enT) {
  if (detail && typeof detail === "object" && typeof detail.message === "string") return new AssistantError(status, detail.message, detail.code);
  if (status === 503) return new AssistantError(status, t("fz.fa.unavailable"), "not_configured");
  if (typeof detail === "string" && detail) return new AssistantError(status, detail);
  // Gövdesiz / JSON olmayan 502-504: yanıt uygulamadan değil ağ geçidinden (deploy sırasında ya da süreç yeniden başlarken) gelir
  if (status === 502 || status === 503 || status === 504) return new AssistantError(status, t("fz.fa.gateway", { status }), "gateway");
  return new AssistantError(status, t("fz.fa.failed", { status }));
}

async function req(method, path, { body, form, base = "/api/fantasy-assistant" } = {}) {
  const headers = {};
  try { const t = localStorage.getItem(TOKEN_KEY); if (t) headers.Authorization = `Bearer ${t}`; } catch { /* özel mod */ }
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(apiUrl(`${base}${path}`), {
    method, headers, cache: "no-store", body: form || (body !== undefined ? JSON.stringify(body) : undefined),
  });
  if (!res.ok) {
    let b; try { b = await res.json(); } catch { /* gövde yok */ }
    // Yeni biçim ({detail, code, params}): kodlu string detail çevrilir; eski {detail:{code,message}} aynen parseDetail'e gider.
    const d = typeof b?.detail === "string" ? errorTextNow(b) : b?.detail;
    throw parseDetail(res.status, d, nowT());
  }
  return res.json();
}

const YAHOO = "/api/fantasy/yahoo";

export const fa = {
  status: () => req("GET", "/status"),
  leagues: () => req("GET", "/leagues"),
  createLeague: (b) => req("POST", "/leagues", { body: b }),
  league: (id) => req("GET", `/leagues/${id}`),
  deleteLeague: (id) => req("DELETE", `/leagues/${id}`),
  join: (code) => req("POST", "/leagues/join", { body: { code } }),
  rotateInvite: (id) => req("POST", `/leagues/${id}/invite`),
  revokeInvite: (id) => req("DELETE", `/leagues/${id}/invite`),
  setMyTeam: (id, teamId) => req("PUT", `/leagues/${id}/my-team`, { body: { team_id: teamId } }),
  deleteTeam: (lid, tid) => req("DELETE", `/leagues/${lid}/teams/${tid}`),
  screenshot: (leagueId, file) => {
    const form = new FormData();
    form.append("league_id", String(leagueId));
    form.append("file", file);
    return req("POST", "/screenshot", { form });
  },
  saveTeam: (lid, body) => req("PUT", `/leagues/${lid}/team`, { body }),
  chat: (b) => req("POST", "/chat", { body: b }),
  // Yahoo Fantasy (OAuth) — giriş yöntemi DEĞİL, lig kaynağı
  yahooStatus: () => req("GET", "/status", { base: YAHOO }),
  yahooConnect: (lang) => req("GET", `/connect${lang ? `?lang=${encodeURIComponent(lang)}` : ""}`, { base: YAHOO }),                 // → {url}; istemci oraya gider (başlık taşımayan gezinti yok)
  yahooLeagues: () => req("GET", "/leagues", { base: YAHOO }),
  yahooImport: (league_key) => req("POST", "/leagues/import", { body: { league_key }, base: YAHOO }),
  yahooSync: (id, force = false) => req("POST", `/sync/${id}${force ? "?force=true" : ""}`, { base: YAHOO }),
  yahooDisconnect: () => req("POST", "/disconnect", { base: YAHOO }),
  yahooRoster: (size) => req("GET", `/roster?size=${size}`, { base: YAHOO }),
};

// ── Saf yardımcılar ─────────────────────────────────────────────────────────

/** "coming soon" durumu: durum yok/yüklenmedi dışında yalnız configured === false. */
export const isComingSoon = (status) => !!status && status.configured === false;

export function quotaText(left, t = enT) {
  if (!left) return "";
  return t("fz.fa.quota", { chat: left.chat, screenshot: left.screenshot });
}

/** Aylık bütçe dolmaya yakınsa kullanıcıya nazik uyarı (sunucu %95'te zaten durdurur). */
export const nearLimit = (status) => !!status && status.month_spend_pct >= 90;

export function validateImage(file, t = enT) {
  if (!file) return t("fz.fa.img.choose");
  if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type)) return t("fz.fa.img.type");
  if (file.size > MAX_IMAGE_MB * 1024 * 1024) return t("fz.fa.img.large", { mb: MAX_IMAGE_MB });
  return "";
}

export const unmatchedCount = (players) => players.filter((p) => p.player_id == null).length;

/** Taslak satırlarını PUT gövdesine çevirir; boş adlar atılır, düzenlenen isimde eski id korunmaz. */
export function draftToPayload({ teamId = null, name, isMine, players }) {
  return {
    team_id: teamId, name: name.trim(), is_mine: !!isMine,
    players: players.filter((p) => p.raw_name.trim()).map((p) => ({
      raw_name: p.raw_name.trim(), player_id: p.edited ? null : (p.player_id ?? null),
    })),
  };
}

/** Sunucuya gidecek geçmiş: yalnız son N mesaj, yalnız {role, content}. */
export function trimHistory(messages, n = HISTORY_LIMIT) {
  return messages.filter((m) => (m.role === "user" || m.role === "assistant") && m.content && !m.error)
    .slice(-n).map(({ role, content }) => ({ role, content }));
}

export const SUGGESTIONS = [
  "Who is the best waiver pickup for my team?",
  "Suggest a trade that helps me.",
  "Which of my players should I sell high?",
];
/** Önerilen sorular, seçili dilde (sunucuya olduğu gibi mesaj olarak gider). */
export const suggestions = (t = enT) => [1, 2, 3].map((i) => t(`fz.fa.sugg.${i}`));

// ── Paylaşılan lig ──────────────────────────────────────────────────────────

const JOIN_KEY = "fa_pending_join";    // girişsiz gelen davet kodu giriş sonrası için saklanır (sessionStorage)

/** "?join=KOD" → KOD (boş/yok → ""). Yalnız güvenli URL-safe karakterler kabul edilir. */
export function joinCodeFromSearch(search) {
  const v = new URLSearchParams(search || "").get("join") || "";
  return /^[A-Za-z0-9_-]{6,64}$/.test(v) ? v : "";
}

export function inviteUrl(origin, code) {
  return code ? `${origin}/basketball/fantasy/league-assistant?join=${encodeURIComponent(code)}` : "";
}

export function savePendingJoin(code) { try { code ? sessionStorage.setItem(JOIN_KEY, code) : sessionStorage.removeItem(JOIN_KEY); } catch { /* özel mod */ } }
export function takePendingJoin() { try { return sessionStorage.getItem(JOIN_KEY) || ""; } catch { return ""; } }

/** "updated 2 days ago by X" (iso UTC; now test için enjekte edilebilir). */
export function updatedText(team, now = Date.now(), t = enT, tp = enTp) {
  if (!team?.updated_at) return "";
  const sec = Math.max(0, Math.round((now - Date.parse(team.updated_at)) / 1000));
  const [n, unit] = sec < 90 ? [null, "now"] : sec < 5400 ? [Math.round(sec / 60), "minute"]
    : sec < 129600 ? [Math.round(sec / 3600), "hour"] : [Math.round(sec / 86400), "day"];
  const when = n === null ? t("fz.fa.ago.now") : tp(`fz.fa.ago.${unit}`, n);
  return team.updated_by ? t("fz.fa.updated_by", { when, name: team.updated_by }) : t("fz.fa.updated", { when });
}

/** Giriş/kayıt sonrası dönüş yolu (`/login?next=`): asistan sayfası + varsa davet kodu (yeni sekme/e-posta onayında da kaybolmaz). */
export function assistantNext(code, connect = false) {
  const base = "/basketball/fantasy/league-assistant";
  const q = [];
  if (code && /^[A-Za-z0-9_-]{6,64}$/.test(code)) q.push(`join=${encodeURIComponent(code)}`);
  if (connect) q.push("connect=yahoo");
  return q.length ? `${base}?${q.join("&")}` : base;
}

// Giriş sonrası otomatik Yahoo onayı: "?connect=yahoo" (girişsiz basıldıysa giriş/kayıt → next → buraya döner)
const CONNECT_KEY = "fa_pending_yahoo";
export const connectFromSearch = (search) => new URLSearchParams(search || "").get("connect") === "yahoo";
export function savePendingConnect(on) { try { on ? sessionStorage.setItem(CONNECT_KEY, "1") : sessionStorage.removeItem(CONNECT_KEY); } catch { /* özel mod */ } }
export function takePendingConnect() { try { return sessionStorage.getItem(CONNECT_KEY) === "1"; } catch { return false; } }

/** Yahoo yetkilendirme adresini alıp oraya gider (sunucu {url} döner; tarayıcı gezintisi Authorization başlığı taşıyamaz). */
export async function startYahooConnect(lang) {
  const { url } = await fa.yahooConnect(lang);
  window.location.href = url;
}

/** Sayfa adresi: giriş yapmamışsa giriş → (next) Yahoo onayı; yapmışsa null (doğrudan bağlanılır). */
export const yahooLoginPath = () => `/login?next=${encodeURIComponent(assistantNext("", true))}`;

// ── Yahoo ───────────────────────────────────────────────────────────────────

/** Callback dönüşü: "?yahoo=connected" / "?yahoo=error&reason=…" → {kind, message} (yoksa null). */
export function yahooReturn(search, t = enT) {
  const q = new URLSearchParams(search || "");
  const v = q.get("yahoo");
  if (v === "connected") return { kind: "ok", message: t("fz.fa.yahoo.connected") };
  if (v === "error") {
    const reason = q.get("reason");
    const why = ["in_use", "denied", "unavailable", "failed"].includes(reason) ? t(`fz.fa.yahoo.${reason}`) : null;
    return { kind: "err", message: why || t("fz.fa.yahoo.error") };
  }
  return null;
}

/** Sunucu SQLite zamanı ("YYYY-MM-DD HH:MM:SS", UTC) → ISO. */
export const sqlUtc = (ts) => (ts ? `${String(ts).replace(" ", "T")}Z` : null);

/** "synced 3 hours ago" (ts: sunucu UTC zamanı). */
export function syncedText(ts, now = Date.now(), t = enT, tp = enTp) {
  const iso = sqlUtc(ts);
  if (!iso) return t("fz.fa.sync.never");
  const sec = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (sec < 90) return t("fz.fa.sync.now");
  if (sec < 5400) return t("fz.fa.sync.min", { n: Math.round(sec / 60) });
  if (sec < 129600) return tp("fz.fa.sync.hour", Math.round(sec / 3600));
  return tp("fz.fa.sync.day", Math.round(sec / 86400));
}

/** İçe aktarma/senkron sonucu → kullanıcıya özet satırlar (eşleşmeyenler dahil). */
export function importSummary(r, t = enT, tp = enTp) {
  if (!r) return [];
  if (r.skipped) return [t("fz.fa.imp.skipped")];
  const out = [t("fz.fa.imp.read", { teams: r.teams, players: r.players })];
  if (r.unmatched?.length) out.push(tp("fz.fa.imp.unmatched", r.unmatched.length, { names: `${r.unmatched.slice(0, 8).map((u) => u.name).join(", ")}${r.unmatched.length > 8 ? "…" : ""}` }));
  for (const w of r.warnings || []) out.push(w);
  return out;
}
