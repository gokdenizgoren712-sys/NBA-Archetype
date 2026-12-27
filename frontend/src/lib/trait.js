// Arketip etiketi: "{trait_adj} {primary_arch}" (örn. "Gravity Engine"). Alan yoksa/null ise bugünkü görünüm birebir (yalnız primary_arch).
// Filtre, renk/ikon eşlemesi, URL ve sözlük anahtarları primary_arch ile çalışmaya devam eder — bu yalnız GÖSTERİM.
export const TRAIT_DATA_FROM = "2013-14";

const str = (v) => (typeof v === "string" && v.trim() ? v.trim() : null);

/** Birinci sıfat (yoksa null). */
export const traitAdj = (p) => str(p?.trait_adj);
/** İkinci sıfat (yalnız oyuncu sayfasında küçük ikincil metin). */
export const traitAdj2 = (p) => str(p?.trait_adj2);
/** Sıfat tahmini mi? (yalnız sıfat varken anlamlı) */
export const traitEst = (p) => !!traitAdj(p) && p?.trait_est === true;

/** Düz metin etiket (SEO, aria, title için): sıfat + arketip. */
export function archLabel(p, arch = p?.primary_arch) {
  const a = traitAdj(p);
  return a ? `${a} ${arch ?? ""}`.trim() : (arch ?? "");
}

/** İki kaynaktan (liste satırı, detay) ilk tanımlı sıfat alanlarını birleştirir. */
export function traitOf(...srcs) {
  const pick = (k) => { for (const s of srcs) if (s && s[k] != null) return s[k]; return undefined; };
  return { trait_adj: pick("trait_adj"), trait_adj2: pick("trait_adj2"), trait_est: pick("trait_est") };
}

/** 2013-14 öncesi sezon mu? ("2009-10" → true). Sezon biçimi bozuksa false. */
export function isBeforeTraitData(season) {
  const m = /^(\d{4})-\d{2}$/.exec(String(season || ""));
  return !!m && Number(m[1]) < Number(TRAIT_DATA_FROM.slice(0, 4));
}
