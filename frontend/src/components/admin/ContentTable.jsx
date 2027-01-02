import { useState } from "react";
import { downloadCsv } from "../../lib/contentCsv";
import ShareCard from "./ShareCard";

// Content Studio'nun TEK genel tablo bileşeni: sunucudan gelen {key,title,columns,rows,note}'u çizer.
// Fantasy sekmesi de aynı bileşeni kullanır — kolonlar yanıttan gelir, burada sabit kolon yok.
// Ek sunucu alanları sessizce yok sayılır (sözlük genişleyebilir).

// Her sütun: en az `min` px (yazı kesilmesin), kalan genişliği `fr` oranında paylaşır. Tablonun toplam
// minimum genişliği sütunların minimumları + boşluklar; dar ekranda yatay kaydırılır.
const GAP = 16;
const spec = (c) => {
  if (c.align === "r") return { min: 46, fr: 0.5 };
  if (c.key === "tags") return { min: 230, fr: 2 };
  if (["player", "title", "name"].includes(c.key)) return { min: 130, fr: 1.4 };
  if (c.key === "date") return { min: 92, fr: 0.8 };
  return { min: 66, fr: 0.9 };
};

export default function ContentTable({ table, kind, label, source, onPost }) {
  const [share, setShare] = useState(false);
  const cols = table.columns || [];
  const rows = table.rows || [];
  const specs = cols.map(spec);
  const template = specs.map(x => `minmax(${x.min}px,${x.fr}fr)`).join(" ");
  const minWidth = specs.reduce((n, x) => n + x.min, 0) + GAP * Math.max(cols.length - 1, 0);
  return (
    <section className="cs-block" aria-label={table.title}>
      <div className="ad-h2">
        <b>{table.title}</b>
        <span className="cs-actions">
          {onPost && <button className="ad-sm" onClick={() => onPost({
            title: table.title.replace(/\s*\(.*\)\s*$/, ""), link_table: table.key, link_tab: source?.tab || "",
            link_period: source?.date || source?.start || source?.week || "",
          })}>Create post</button>}
          <button className="ad-sm" aria-expanded={share} onClick={() => setShare(v => !v)} disabled={!rows.length}>Share image</button>
          <button className="ad-sm" onClick={() => downloadCsv(table, kind, label)} disabled={!rows.length}>Download CSV</button>
        </span>
      </div>
      {share && rows.length > 0 && (
        <ShareCard table={table} kind={kind} source={source} onPost={onPost} onClose={() => setShare(false)} />
      )}
      {rows.length === 0 ? (
        <p className="ad-note">No rows.</p>
      ) : (
        <div className="ad-table scroll cs-table" style={{ "--cols": template, "--min": `${minWidth}px` }}>
          <div className="ad-th">{cols.map(c => <span key={c.key} className={c.align === "r" ? "r" : undefined}>{c.label}</span>)}</div>
          {rows.map((r, i) => (
            <div key={i} className="ad-tr cs-tr">
              {cols.map(c => (
                <span key={c.key} className={`${c.align === "r" ? "r" : ""}${c.key === "player" ? " main" : ""}${c.key === "tags" ? " tags" : ""}`.trim() || undefined}>
                  {r[c.key] ?? ""}
                </span>
              ))}
            </div>
          ))}
        </div>
      )}
      {table.note && <p className="ad-note cs-note">{table.note}</p>}
    </section>
  );
}
