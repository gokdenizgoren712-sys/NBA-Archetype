// Çeviri çekirdeği — React'ten bağımsız saf fonksiyonlar (node --test ile sınanır).
// LanguageContext bunları sarar. Yeni dil eklemek: LANGS'a kod + index.js'e sözlük.

export const LANGS = ["en", "tr"];
export const DEFAULT_LANG = "en";
export const LOCALES = { en: "en-US", tr: "tr-TR" };

/** Dil seçimi: kayıtlı seçim > tarayıcı dili (tr*) > EN. Geçersiz kayıt yok sayılır. */
export function detectLang(stored, navigatorLang) {
  if (LANGS.includes(stored)) return stored;
  const nav = String(navigatorLang || "").toLowerCase();
  const hit = LANGS.find((l) => nav === l || nav.startsWith(l + "-"));
  return hit || DEFAULT_LANG;
}

/** "{n}" yer tutucularını doldurur; verilmeyen değişken olduğu gibi kalır. */
export function interpolate(str, vars) {
  if (!vars) return str;
  return str.replace(/\{(\w+)\}/g, (m, k) => (vars[k] === undefined || vars[k] === null ? m : String(vars[k])));
}

/** Sözlükte arar: dil → EN. Bulamazsa undefined (çağıran karar verir). */
export function lookup(dicts, lang, key) {
  const own = dicts[lang] && dicts[lang][key];
  if (own !== undefined) return own;
  return dicts[DEFAULT_LANG] && dicts[DEFAULT_LANG][key];
}

/** t(key, vars): dil → EN → anahtarın kendisi. Bilinmeyen dil kodu EN'e düşer (TR'ye değil). */
export function translate(dicts, lang, key, vars, onMissing) {
  const v = lookup(dicts, lang, key);
  if (v === undefined) { if (onMissing) onMissing(key); return interpolate(String(key), vars); }
  return interpolate(v, vars);
}

/** Çoğul: `${key}_one` / `${key}_other` (Intl.PluralRules). {n} otomatik eklenir. */
export function translatePlural(dicts, lang, key, n, vars, onMissing) {
  const rule = new Intl.PluralRules(LOCALES[lang] || LOCALES[DEFAULT_LANG]).select(n);
  const k = lookup(dicts, lang, `${key}_${rule}`) !== undefined ? `${key}_${rule}` : `${key}_other`;
  return translate(dicts, lang, k, { n, ...vars }, onMissing);
}

/** Etiket anahtarı: "Higher / Lower" → "nav.higher_lower". Menü ve breadcrumb İngilizce etiketlerinden türetilir. */
export function labelKey(label) {
  return "nav." + String(label).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

/** Etiketi çevirir; sözlükte yoksa etiketin kendisi (ör. oyuncu adı, admin alt başlığı) döner. */
export function translateLabel(dicts, lang, label) {
  const v = lookup(dicts, lang, labelKey(label));
  return v === undefined ? label : v;
}

// ── Sayı / tarih / yüzde ────────────────────────────────────────────────
export const localeOf = (lang) => LOCALES[lang] || LOCALES[DEFAULT_LANG];
export const fmtNumber = (lang, n, opts) => (Number.isFinite(Number(n)) ? new Intl.NumberFormat(localeOf(lang), opts).format(Number(n)) : "—");
/** p: 0–1 oranı → "%45" (TR) / "45%" (EN). */
export const fmtPct = (lang, p, digits = 0) =>
  Number.isFinite(Number(p)) ? new Intl.NumberFormat(localeOf(lang), { style: "percent", maximumFractionDigits: digits, minimumFractionDigits: digits }).format(Number(p)) : "—";
export function fmtDate(lang, d, opts = { dateStyle: "medium" }) {
  const date = d instanceof Date ? d : new Date(d);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(localeOf(lang), opts).format(date);
}

/** "Metin {a} ve {b}" → ["Metin ", "a", " ve ", "b", ""] (çift indeks metin, tek indeks değişken adı).
    Metin içine bağlantı/kalın gibi düğüm gömmek için; sözcük sırası dile göre değişebilir. */
export function splitTemplate(str) {
  return String(str).split(/\{(\w+)\}/);
}
