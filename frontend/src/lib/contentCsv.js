// Content Studio — tablo → CSV (sunucu sözleşmesi: {key,title,columns:[{key,label,align?}],rows:[{…}]}).
// Saf fonksiyonlar (node --test ile test edilir); indirme yalnız tarayıcıda.

// Excel'de formül olarak çalışmasın: metin hücresi = + @ ile (ya da sayı olmayan - ile) başlıyorsa başına ' koy.
// Sayılar (ör. -4.5) olduğu gibi kalır.
export function csvCell(v) {
  if (v === null || v === undefined) return "";
  let s = String(v);
  if (typeof v === "string" && /^[=+@]/.test(s)) s = `'${s}`;
  else if (typeof v === "string" && /^-/.test(s) && !/^-?\d+(\.\d+)?$/.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function tableToCsv(table) {
  const cols = table?.columns || [];
  const head = cols.map(c => csvCell(c.label)).join(",");
  const lines = (table?.rows || []).map(r => cols.map(c => csvCell(r[c.key])).join(","));
  return [head, ...lines].join("\r\n");
}

const slug = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

// primary-arch_last-night_2026-12-12_top.csv
export function csvFilename(kind, label, table) {
  return ["primary-arch", slug(kind), slug(label), slug(table?.key)].filter(Boolean).join("_") + ".csv";
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadCsv(table, kind, label) {
  // BOM: Excel UTF-8'i doğru okusun (Jokić, Dončić)
  downloadBlob(new Blob(["\uFEFF" + tableToCsv(table)], { type: "text/csv;charset=utf-8" }), csvFilename(kind, label, table));
}
