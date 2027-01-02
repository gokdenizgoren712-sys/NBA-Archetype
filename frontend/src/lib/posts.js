// Content Studio gönderi takvimi — SAF yardımcılar (node --test). Sunucu: api/social_posts.py.
// Boş sonuç alanı null gider (0 değil).

export const STATUSES = [["idea", "Idea"], ["draft", "Draft"], ["ready", "Ready"], ["posted", "Posted"]];
export const FORMATS = ["Reels", "Carousel", "Single image", "Story"];

// Ekibin Excel sütun sırası ve adları; sondakiler sayfanın ek alanları. İçe aktarma aynı adları tanır.
export const CSV_COLUMNS = [
  ["ext_no", "#"], ["planned_date", "Tarih"], ["title", "Post"], ["format", "Format"], ["duration_s", "Süre (sn)"],
  ["viewers", "İzleyici"], ["non_follower_pct", "Takipçi olmayan"], ["engagement_pct", "Etkileşim"], ["sends", "Gönderme"],
  ["skip_pct", "Geçme oranı"], ["avg_watch_s", "Ort. izlenme (sn)"], ["likes", "Beğeni"], ["comments", "Yorum"],
  ["saves", "Kaydetme"], ["profile_visits", "Profil ziyareti"], ["follows", "Takip"], ["views", "Görüntülenme"],
  ["traffic_sources", "Kaynak dağılımı"], ["notes", "Notlar"],
  ["planned_time", "Saat"], ["status", "Durum"], ["owner", "Sorumlu"], ["caption", "Metin"], ["ig_url", "Instagram linki"],
];

export const RESULT_FIELDS = [
  ["duration_s", "Length (s)"], ["viewers", "Viewers"], ["non_follower_pct", "Non-followers %"], ["engagement_pct", "Engagement %"],
  ["sends", "Sends"], ["skip_pct", "Skip rate %"], ["avg_watch_s", "Avg watch (s)"], ["likes", "Likes"], ["comments", "Comments"],
  ["saves", "Saves"], ["profile_visits", "Profile visits"], ["follows", "Follows"], ["views", "Views"],
];

const TEXT = ["status", "ext_no", "title", "caption", "format", "owner", "ig_url", "link_tab", "link_table",
  "link_period", "link_player", "notes", "traffic_sources"];

export function toForm(post = {}) {
  const f = {};
  for (const k of TEXT) f[k] = post[k] ?? "";
  for (const [k] of RESULT_FIELDS) f[k] = post[k] === null || post[k] === undefined ? "" : String(post[k]);
  f.planned_date = post.planned_date || "";
  f.planned_time = post.planned_time || "";
  f.status = post.status || "idea";
  if (post.id) { f.id = post.id; f.version = post.version; }
  return f;
}

// → {body} ya da {error}
export function toPayload(form) {
  const body = { ...form, planned_date: form.planned_date || null, planned_time: form.planned_time || null };
  if (!String(form.title || "").trim()) return { error: "Add a title." };
  if (form.ig_url && !/^https:\/\/\S+$/i.test(form.ig_url.trim())) return { error: "The Instagram link must start with https://" };
  for (const [k, label] of RESULT_FIELDS) {
    const raw = String(form[k] ?? "").trim().replace(",", ".");
    if (raw === "") { body[k] = null; continue; }
    const n = Number(raw);
    if (!Number.isFinite(n) || n < 0) return { error: `${label}: enter a number, or leave it empty.` };
    body[k] = n;
  }
  return { body };
}

const iso = (d) => d.toISOString().slice(0, 10);
const utc = (s) => new Date(`${s}T00:00:00Z`);
export function addDays(day, n) { const d = utc(day); d.setUTCDate(d.getUTCDate() + n); return iso(d); }
// Günü içeren Pazartesi→Pazar
export function weekDays(day) {
  const monday = addDays(day, -((utc(day).getUTCDay() + 6) % 7));
  return Array.from({ length: 7 }, (_, i) => addDays(monday, i));
}
export function todayLocal(now = new Date()) {
  const p = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

export function exportTable(posts) {
  const rows = [...(posts || [])].sort((a, b) => String(a.planned_date || "9999").localeCompare(String(b.planned_date || "9999")) || a.id - b.id);
  return { key: "posts", columns: CSV_COLUMNS.map(([key, label]) => ({ key, label })), rows };
}

// Excel'in Türkçe Windows'ta kaydettiği CSV UTF-8 olmayabilir
export function decodeCsv(buffer) {
  try { return new TextDecoder("utf-8", { fatal: true }).decode(buffer); }
  catch { return new TextDecoder("windows-1254").decode(buffer); }
}

export function errorText(data, fallback = "Request failed") {
  const d = data?.detail;
  if (Array.isArray(d)) return d.map(e => `${e.loc?.[e.loc.length - 1] || "field"}: ${e.msg}`).join("; ");
  return d || fallback;
}

// Çakışma kutusu: onların kaydında benimkinden farklı olan alanlar → [etiket, onların değeri]
export function differences(mine, theirs) {
  const other = toForm(theirs);
  const labels = { status: "Status", planned_date: "Date", planned_time: "Time", title: "Title", caption: "Caption", format: "Format",
    owner: "Owner", ig_url: "Instagram link", notes: "Notes", traffic_sources: "Traffic sources", ...Object.fromEntries(RESULT_FIELDS) };
  return Object.entries(labels).filter(([k]) => String(mine[k] ?? "").trim() !== String(other[k] ?? "")).map(([k, l]) => [l, other[k] || "empty"]);
}
