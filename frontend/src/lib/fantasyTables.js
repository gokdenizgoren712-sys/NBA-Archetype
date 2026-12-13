// Fantasy hafta yanıtı (sections) → Content Studio'nun genel tablo biçimi. Saf fonksiyon (node --test).
// type: rank | text | int | num | pct → sayısal türler sağa hizalı.
const RIGHT = new Set(["rank", "int", "num", "pct"]);

export const fantasyTables = (sections) => (sections || []).map(sec => ({
  key: sec.id, title: sec.title, note: sec.note, rows: sec.rows || [],
  columns: (sec.columns || []).map(c => ({ key: c.key, label: c.label, align: RIGHT.has(c.type) ? "r" : undefined })),
}));
