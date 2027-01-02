// Paylaşım kartı paneli (PNG) — tablo başlığının altında açılır; her şey tarayıcıda üretilir.
// Sözleşme (ContentTable çağırır):
//   table  : {key, title, columns, rows}  — kartın kaynağı
//   kind   : "Last night" | "Last week" | "Fantasy week" (dosya adı)
//   source : {tab, date?, start?, end?, week?} — karttaki tarih/hafta ve gönderi bağlantısı
//   onPost : (link) => void — kaynak bilgisi dolu gönderi taslağı aç (yoksa düğme çizilmez)
// Yerleşim ve çizim saf modülde: lib/shareCard.js (node --test).
import { useEffect, useMemo, useRef, useState } from "react";
import { Logo, LogoMono } from "../BrandIcons";
import { RankItMark } from "../../rankit/redesign/BrandMark";
import {
  SIZES, FONT_LOADS, FONT_SAMPLE, COLORS, buildCard, paintCard, periodLabel, metricColumns, defaultMetric,
  rowName, rowSub, fmtValue, groupsOf, topRows, playerStats,
} from "../../lib/shareCard";
import { downloadBlob } from "../../lib/contentCsv";

const slug = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
  .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

// Markayı tek kaynaktan al: gizli SVG bileşenini seri hale getirip resme çevir (aynı köken, tuvali kirletmez)
function svgImage(svg) {
  return new Promise((resolve) => {
    if (!svg) { resolve(null); return; }
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(svg))}`;
  });
}

// Yazılar ve logolar hazır olmadan çizme
function useAssets(marks) {
  const [assets, setAssets] = useState(null);
  useEffect(() => {
    let live = true;
    const box = marks.current;
    const fonts = Promise.all(FONT_LOADS.map(f => document.fonts.load(f, FONT_SAMPLE)));
    const imgs = Promise.all(["pa", "paMono", "rankit"].map(n => svgImage(box?.querySelector(`[data-mark="${n}"] svg`))));
    Promise.all([fonts, imgs])
      .then(([, [pa, paMono, rankit]]) => { if (live) setAssets({ pa, paMono, rankit }); })
      .catch(() => { if (live) setAssets({ failed: true }); });
    return () => { live = false; };
  }, [marks]);
  return assets;
}

export default function ShareCard({ table, kind, source, onPost, onClose }) {
  const canvas = useRef(null);
  const marks = useRef(null);
  const assets = useAssets(marks);
  const groups = useMemo(() => groupsOf(table), [table]);
  const metrics = useMemo(() => metricColumns(table), [table]);

  const [type, setType] = useState("top5");
  const [size, setSize] = useState("feed");
  const [title, setTitle] = useState(table.title.replace(/\s*\(.*\)\s*$/, ""));
  const [metricPick, setMetric] = useState("");
  const [groupPick, setGroup] = useState("");
  const [order, setOrder] = useState("table");
  const [rowIndex, setRowIndex] = useState(0);
  const [rankit, setRankit] = useState(false);
  const [msg, setMsg] = useState("");

  // Tablo yenilenirse eski seçim geçersiz kalabilir → türet
  const metric = metrics.some(c => c.key === metricPick) ? metricPick : defaultMetric(table);
  const group = groups.includes(groupPick) ? groupPick : (groups[0] || "");
  const list = useMemo(() => (table.rows || []).filter(r => !group || r.category === group), [table, group]);
  const row = list[rowIndex] || list[0];
  const metricLabel = metrics.find(c => c.key === metric)?.label || "";
  const period = periodLabel(source);

  const spec = useMemo(() => ({
    kind: type, size, title, period, rankit,
    metricLabel: [group, metricLabel].filter((v, i, a) => v && a.indexOf(v) === i).join(" · "),
    rows: topRows(table, { metric, group, order }).map(r => ({ name: rowName(r), sub: rowSub(r, metric), value: fmtValue(r[metric], metric) })),
    player: row && {
      name: rowName(row), meta: [row.team, row.opp, row.arch].filter(Boolean).join("  ·  "),
      value: fmtValue(row[metric], metric), tags: row.tags || row.strengths || "", stats: playerStats(table, row, metric),
    },
  }), [type, size, title, period, rankit, group, metric, metricLabel, order, row, table]);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !assets || assets.failed) return;
    const ctx = c.getContext("2d");
    const measure = (t, f) => { ctx.font = f; return ctx.measureText(t).width; };
    const card = buildCard(spec, measure);
    if (c.width !== card.w || c.height !== card.h) { c.width = card.w; c.height = card.h; }
    paintCard(ctx, card, assets);
  }, [spec, assets]);

  const filename = () => ["primary-arch", slug(kind), slug(source?.date || source?.start || source?.week), slug(type === "top5" ? table.key : rowName(row)), size]
    .filter(Boolean).join("_") + ".png";

  const download = () => {
    setMsg("");
    canvas.current.toBlob((blob) => {
      if (blob) downloadBlob(blob, filename());
      else setMsg("Could not create the image. Try again.");
    }, "image/png");
  };

  const createPost = () => onPost({
    title, format: size === "story" ? "Story" : "Single image",
    link_table: table.key, link_period: source?.date || source?.start || source?.week || "", link_tab: source?.tab || "",
    link_player: type === "player-row" ? rowName(row) : "",
  });

  const ready = assets && !assets.failed && (type === "top5" ? spec.rows.length : row);

  return (
    <div className="cs-share" role="group" aria-label={`Share image for ${table.title}`}>
      <span ref={marks} hidden>
        <span data-mark="pa"><Logo size={240} /></span>
        <span data-mark="paMono"><LogoMono size={240} color={COLORS.ink} /></span>
        <span data-mark="rankit"><RankItMark size={240} /></span>
      </span>
      <div className="cs-share-form">
        <label>Card
          <select value={type} onChange={e => setType(e.target.value)}>
            <option value="top5">Top 5 list</option>
            <option value="player-row">Single row</option>
          </select>
        </label>
        <label>Size
          <select value={size} onChange={e => setSize(e.target.value)}>
            {Object.entries(SIZES).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
          </select>
        </label>
        <label className="wide">Title on the card
          <input type="text" value={title} maxLength={90} onChange={e => setTitle(e.target.value)} />
        </label>
        {groups.length > 0 && (
          <label>Category
            <select value={group} onChange={e => { setGroup(e.target.value); setRowIndex(0); }}>
              {groups.map(g => <option key={g} value={g}>{g}</option>)}
            </select>
          </label>
        )}
        <label>Big number
          <select value={metric} onChange={e => setMetric(e.target.value)}>
            {metrics.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </label>
        {type === "top5" ? (
          <label>Order
            <select value={order} onChange={e => setOrder(e.target.value)}>
              <option value="table">As in the table</option>
              <option value="value">By the big number</option>
            </select>
          </label>
        ) : (
          <label>Row
            <select value={rowIndex} onChange={e => setRowIndex(Number(e.target.value))}>
              {list.map((r, i) => <option key={i} value={i}>{i + 1}. {rowName(r)}</option>)}
            </select>
          </label>
        )}
        <label className="check">
          <input type="checkbox" checked={rankit} onChange={e => setRankit(e.target.checked)} />
          Add the RankIt logo
        </label>
        <div className="cs-share-actions">
          <button className="ad-btn" onClick={download} disabled={!ready}>Download PNG</button>
          {onPost && <button className="ad-btn ghost" onClick={createPost} disabled={!ready}>Create post</button>}
          <button className="ad-link" onClick={onClose}>Close</button>
        </div>
        {assets?.failed && <p className="ad-note" role="alert">Fonts did not load. Reload the page.</p>}
        {msg && <p className="ad-note" role="alert">{msg}</p>}
      </div>
      <div className={`cs-share-preview ${size}`}>
        <canvas ref={canvas} width={SIZES[size].w} height={SIZES[size].h} role="img" aria-label={`Preview: ${title}`} />
        {!assets && <span className="ad-note">Loading fonts…</span>}
      </div>
    </div>
  );
}
