// Sunucu hata gövdesi → kullanıcı metni. Gövde: { detail (EN, aynen), code, params? }.
// code varsa sözlükteki `err.<code>` (params ile) gösterilir; sözlükte yoksa, code yoksa ya da genel kodsa
// (detail dinamik sunucu metni) detail'e düşülür. Eski `{detail:{code,message}}` gövdeleri (fantasy asistanı,
// franchise) bu yolun dışında: detail.message'a düşer, davranış değişmez. Kaynak: api/error_codes.json.
import { DICTS } from "./index.js";
import { detectLang, translate } from "./core.js";

/** detail'i dinamik sunucu metni olan kodlar: çevrilmez, detail gösterilir. */
export const GENERIC_CODES = new Set([
  "fantasy.invalid_request", "arcade.invalid_request", "capspace.invalid_request", "rosters.profile_save_failed",
]);

/** t: (key, vars) => string (useLang().t). Hiçbir şey bulunamazsa undefined — çağıran kendi yedek metnini kullanır. */
export function errorText(t, body) {
  if (!body || typeof body !== "object") return undefined;
  const { code, params, detail } = body;
  if (typeof code === "string" && !GENERIC_CODES.has(code)) {
    const key = `err.${code}`;
    const s = t(key, params);
    if (typeof s === "string" && s && s !== key) return s;
  }
  if (typeof detail === "string" && detail) return detail;
  if (detail && typeof detail === "object" && typeof detail.message === "string") return detail.message;
  return undefined;
}

/** Dil bağlamı olmayan yerler (lib/*.js istemcileri) için o anki dil: kayıtlı seçim > tarayıcı > EN. */
export function currentLang() {
  let stored = null;
  try { stored = localStorage.getItem("nba_lang"); } catch { /* özel mod / node */ }
  return detectLang(stored, typeof navigator !== "undefined" ? navigator.language : "");
}

export const errorTextNow = (body, lang = currentLang()) => errorText((key, vars) => translate(DICTS, lang, key, vars), body);
