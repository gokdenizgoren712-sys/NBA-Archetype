// Paylaşım kartı (PNG) — SAF yerleşim ve tuval çizimi. Ağ yok, model yok.
// buildCard(spec, measure) → {w, h, safe, ops}; paintCard(ctx, card, images) ops'u çizer.
// measure(text, font) → piksel genişliği (tarayıcıda canvas measureText, testte sahte).

export const SIZES = {
  feed: { w: 1080, h: 1350, label: "Feed 1080 × 1350", top: 72, bottom: 72 },
  // Story/Reels: Instagram arayüzü üstü ve altı kapatır → güvenli alan boş
  story: { w: 1080, h: 1920, label: "Story / Reels 1080 × 1920", top: 260, bottom: 340 },
  square: { w: 1080, h: 1080, label: "Square 1080 × 1080", top: 64, bottom: 64 },
};

// index.css token'larıyla aynı değerler (tuval CSS değişkeni okuyamaz)
export const COLORS = { bg: "#0b0b0b", gold: "#FFB11B", ink: "#f2f2f4", soft: "#a8a8b2", mute: "#8a8a94", line: "#262626", brandLine: "#77736B" };
const DISPLAY = '"Rajdhani", sans-serif';
const BODY = '"Outfit", sans-serif';
export const font = (weight, size, family = BODY) => `${weight} ${size}px ${family}`;
const disp = (size) => font(700, size, DISPLAY);

// Çizimden önce yüklenecek yazılar (örnek metin latin-ext alt kümesini de indirtir)
export const FONT_LOADS = [font(700, 64, DISPLAY), font(600, 32, DISPLAY), font(400, 30), font(500, 30), font(600, 30)];
export const FONT_SAMPLE = "AaÇçĞğİıÖöŞşÜüĆćČčŠšŽžĐđÁáÉéÑñŁłŃńŻż0123456789";

const MARGIN = 72;
const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const fmtDay = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return m ? `${MONTH[+m[2] - 1]} ${+m[3]}, ${m[1]}` : String(iso || "");
};

// Kartın taşıdığı "veri hangi güne/haftaya ait" satırı
export function periodLabel({ tab, date, start, end, week } = {}) {
  if (tab === "night") return date ? fmtDay(date) : "";
  const range = start && end ? `${fmtDay(start).replace(/, \d{4}$/, "")} – ${fmtDay(end)}` : "";
  if (tab === "fantasy") return [week ? `Fantasy week ${week}` : "", range].filter(Boolean).join(" · ");
  return range;
}

// ── Tablo → kart verisi ─────────────────────────────────────────────────────
const NOT_METRIC = new Set(["rank", "min", "gp", "games", "home_pts", "away_pts"]);
const PREFERRED = ["avg", "fp", "value", "diff", "delta", "gmsc", "net", "games_next_week", "margin", "pts"];

export function metricColumns(table) {
  return (table?.columns || []).filter(c => c.align === "r" && c.key !== "rank"
    && (table.rows || []).some(r => Number.isFinite(Number(r[c.key])) && r[c.key] !== "" && r[c.key] !== null));
}

export function defaultMetric(table) {
  const cols = metricColumns(table);
  const hit = PREFERRED.find(k => cols.some(c => c.key === k));
  return hit || (cols.find(c => !NOT_METRIC.has(c.key)) || cols[0])?.key || "";
}

export const rowName = (r) => r?.player || r?.team || (r?.away && r?.home ? `${r.away} @ ${r.home}` : "") || r?.winner || "";

const SUB_STATS = [["pts", "PTS"], ["reb", "REB"], ["ast", "AST"], ["stl", "STL"], ["blk", "BLK"], ["fg3m", "3PM"]];
export function rowSub(r, metric) {
  const who = [r?.player ? r.team : "", r?.opp, r?.record].filter(Boolean).join(" ");
  const stats = SUB_STATS.filter(([k]) => k !== metric && r?.[k] !== undefined && r[k] !== "")
    .slice(0, 3).map(([k, l]) => `${r[k]} ${l}`).join(" · ");
  const extra = r?.away && r?.home ? `${r.away_pts} – ${r.home_pts}` : (stats || r?.arch || "");
  return [who, extra].filter(Boolean).join("   ");
}

export function fmtValue(v, key) {
  if (v === null || v === undefined || v === "") return "–";
  const signed = ["diff", "delta", "net", "edge", "owned_change"].includes(key);
  return signed && Number(v) > 0 ? `+${v}` : String(v);
}

// Sütunda ondalıklı değer varsa hepsi aynı basamakla yazılır (36 → 36.0); tam sayı sütunu tam kalır
export function decimalsOf(rows, key) {
  return Math.max(0, ...(rows || []).map(r => (/^-?\d+\.(\d+)$/.exec(String(r?.[key] ?? ""))?.[1].length || 0)));
}

export function fmtColumn(v, key, rows) {
  const d = decimalsOf(rows, key);
  if (!d || v === null || v === undefined || v === "" || !Number.isFinite(Number(v))) return fmtValue(v, key);
  const s = Number(v).toFixed(d);
  return fmtValue(Number(v) > 0 ? s : s.replace(/^-(0\.0+)$/, "$1"), key);
}

export const groupsOf = (table) => [...new Set((table?.rows || []).map(r => r.category).filter(Boolean))];

// order: "table" (sunucunun sırası) | "value" (seçilen sayıya göre büyükten küçüğe)
export function topRows(table, { metric, group, order = "table", n = 5 } = {}) {
  let rows = table?.rows || [];
  if (group) rows = rows.filter(r => r.category === group);
  if (order === "value" && metric) rows = [...rows].sort((a, b) => (Number(b[metric]) || 0) - (Number(a[metric]) || 0));
  return rows.slice(0, n);
}

// Tek oyuncu kartındaki istatistik ızgarası: satırda dolu olan sayı/metin sütunları
export function playerStats(table, row, metric, max = 9) {
  const skip = new Set(["player", "arch", "team", "opp", "tags", "date", "category", "rank", "source", "strengths", metric]);
  return (table?.columns || []).filter(c => !skip.has(c.key) && row?.[c.key] !== undefined && row[c.key] !== null && row[c.key] !== "")
    .slice(0, max).map(c => ({ label: c.label, value: fmtColumn(row[c.key], c.key, table.rows) }));
}

// ── Metin sığdırma ──────────────────────────────────────────────────────────
// Önce puntoyu küçült, taban puntoda da sığmıyorsa sonunu "…" ile kes (harf bölmeden).
export function fitText(measure, text, maxW, mk, size, minSize) {
  const s0 = String(text ?? "");
  for (let s = size; s >= minSize; s -= 2) if (measure(s0, mk(s)) <= maxW) return { text: s0, size: s, font: mk(s) };
  const chars = Array.from(s0.normalize("NFC"));
  while (chars.length > 1 && measure(`${chars.join("").trimEnd()}…`, mk(minSize)) > maxW) chars.pop();
  return { text: `${chars.join("").trimEnd()}…`, size: minSize, font: mk(minSize) };
}

// Kelime sarma; satır sayısı aşılırsa punto küçülür, en sonda son satır kesilir
export function wrapText(measure, text, maxW, mk, size, minSize, maxLines) {
  const words = String(text ?? "").trim().split(/\s+/).filter(Boolean);
  let lines = [];
  for (let s = size; s >= minSize; s -= 2) {
    lines = [];
    for (const w of words) {
      const cur = lines.length ? `${lines[lines.length - 1]} ${w}` : w;
      if (lines.length && measure(cur, mk(s)) <= maxW) lines[lines.length - 1] = cur;
      else lines.push(w);
    }
    if (lines.length <= maxLines && lines.every(l => measure(l, mk(s)) <= maxW)) return { lines, size: s, font: mk(s) };
  }
  const kept = lines.slice(0, maxLines);
  if (lines.length > maxLines) kept[maxLines - 1] = `${kept[maxLines - 1]} ${lines.slice(maxLines).join(" ")}`;
  return { lines: kept.map(l => fitText(measure, l, maxW, mk, minSize, minSize).text), size: minSize, font: mk(minSize) };
}

// ── Yerleşim ────────────────────────────────────────────────────────────────
// spec: {kind:"top5"|"player-row", size, title, period, rankit, metricLabel,
//        rows:[{name, sub, value}], player:{name, meta, value, stats:[{label,value}], tags}}
export function buildCard(spec, measure) {
  const S = SIZES[spec.size] || SIZES.feed;
  const { w, h } = S;
  const ops = [];
  const inner = w - MARGIN * 2;
  const text = (t, x, y, f, color, align = "left") => ops.push({ op: "text", text: t, x, y, font: f, color, align });
  const rect = (x, y, rw, rh, color) => ops.push({ op: "rect", x, y, w: rw, h: rh, color });

  rect(0, 0, w, h, COLORS.bg);
  rect(0, 0, w, 10, COLORS.gold);

  // Marka satırı (ortak markada iki işaret yan yana, ince gri dikey çizgiyle)
  const top = S.top;
  const mark = 60;
  ops.push({ op: "img", name: "pa", x: MARGIN, y: top, w: mark, h: mark });
  let bx = MARGIN + mark + 18;
  text("PRIMARY ARCH", bx, top + 42, disp(36), COLORS.ink);
  bx += measure("PRIMARY ARCH", disp(36));
  if (spec.rankit) {
    rect(bx + 24, top + 6, 2, 48, COLORS.brandLine);
    // Eşit görünen boy: 12-gen kutusunun 44/48'ini doldurur, RankIt kartı kutusunun tamamını
    const rk = Math.round((mark * 44) / 48);
    ops.push({ op: "img", name: "rankit", x: bx + 50, y: top + (mark - rk) / 2, w: rk, h: rk });
    text("RANKIT", bx + 50 + rk + 14, top + 42, disp(36), COLORS.ink);
  }

  // Başlık ve dönem
  let y = top + mark + (spec.size === "square" ? 36 : 56);
  const title = wrapText(measure, String(spec.title || "").toUpperCase(), inner, disp, spec.size === "square" ? 68 : 84, 44,
    spec.size === "square" ? 2 : 3);
  for (const line of title.lines) {
    y += title.size;
    text(line, MARGIN, y - title.size * 0.14, title.font, COLORS.ink);
  }
  if (spec.period) {
    y += 48;
    const p = fitText(measure, spec.period, inner, (s) => font(500, s), 32, 22);
    text(p.text, MARGIN, y, p.font, COLORS.gold);
  }
  y += spec.size === "square" ? 28 : 40;

  const footY = h - S.bottom;
  rect(MARGIN, footY - 52, inner, 2, COLORS.line);
  text("primaryarch.net", MARGIN, footY - 8, font(600, 30), COLORS.ink);
  const bodyBottom = footY - 76;

  if (spec.kind === "player-row") layoutPlayer(spec, { measure, text, rect }, y, bodyBottom, inner);
  else layoutList(spec, { measure, text, rect, footY }, y, bodyBottom, inner);
  return { w, h, safe: { top: S.top, bottom: h - S.bottom }, ops };
}

function layoutList(spec, { measure, text, rect, footY }, y, bottom, inner) {
  const rows = (spec.rows || []).slice(0, 5);
  if (spec.metricLabel) {
    const m = fitText(measure, spec.metricLabel, inner / 2, (s) => font(500, s), 26, 20);
    text(m.text, MARGIN + inner, footY - 8, m.font, COLORS.mute, "right");
  }
  if (!rows.length) return;
  const rh = Math.min(188, (bottom - y) / 5);
  const y0 = y + Math.max(0, (bottom - y - rh * rows.length) / 2);
  const nameSize = Math.min(54, Math.round(rh * 0.36));
  const subSize = Math.min(30, Math.max(22, Math.round(rh * 0.19)));
  const valSize = Math.min(86, Math.round(rh * 0.58));
  rows.forEach((r, i) => {
    const ry = y0 + rh * i;
    const mid = ry + rh / 2;
    rect(MARGIN, ry, inner, 2, COLORS.line);
    text(String(i + 1), MARGIN, mid + valSize * 0.22, disp(Math.round(valSize * 0.7)), i === 0 ? COLORS.gold : COLORS.mute);
    const nameX = MARGIN + 76;
    const value = fitText(measure, r.value, 250, disp, valSize, 36);
    const valueW = measure(value.text, value.font);
    text(value.text, MARGIN + inner, mid + value.size * 0.34, value.font, i === 0 ? COLORS.gold : COLORS.ink, "right");
    const room = inner - 76 - valueW - 32;
    const name = fitText(measure, r.name, room, disp, nameSize, 32);
    text(name.text, nameX, r.sub ? mid - 2 : mid + name.size * 0.34, name.font, COLORS.ink);
    if (r.sub) {
      const sub = fitText(measure, r.sub, room, (s) => font(400, s), subSize, 20);
      text(sub.text, nameX, mid + subSize + 12, sub.font, COLORS.soft);
    }
  });
}

function layoutPlayer(spec, { measure, text, rect }, y, bottom, inner) {
  const p = spec.player || {};
  const square = spec.size === "square";
  const stats = (p.stats || []).slice(0, square ? 6 : 9);
  const name = wrapText(measure, String(p.name || "").toUpperCase(), inner, disp, square ? 92 : 150, 56, 2);
  const gridRows = Math.ceil(stats.length / 3);
  // İstatistiklerin hepsi sığsın: önce sabit parçalar, kalan yükseklik büyük sayı ile ızgaraya bölünür
  const nameH = name.lines.length * name.size * 0.95;
  const metaH = p.meta ? (square ? 44 : 52) : 0;
  const tagsH = p.tags ? (square ? 40 : 52) : 0;
  const gap = square ? 20 : 36;
  const room = bottom - y - nameH - metaH - tagsH - gap;
  const baseCell = square ? 100 : 132;
  const baseHero = square ? 140 : 250;
  const hero = Math.max(90, Math.min(baseHero, Math.floor((room - gridRows * baseCell) / 0.92)));
  const cellH = gridRows ? Math.max(76, Math.min(baseCell, Math.floor((room - hero * 0.92) / gridRows))) : 0;
  // Kalan yükseklik varsa blok dikeyde ortalanır
  let cy = y + Math.max(0, (room - hero * 0.92 - gridRows * cellH) / 2);
  for (const line of name.lines) {
    cy += name.size * 0.95;
    text(line, MARGIN, cy, name.font, COLORS.ink);
  }
  if (p.meta) {
    cy += metaH;
    const m = fitText(measure, p.meta, inner, (s) => font(500, s), 34, 22);
    text(m.text, MARGIN, cy, m.font, COLORS.soft);
  }
  const value = fitText(measure, p.value, inner * 0.72, disp, hero, 90);
  cy += value.size * 0.92;
  text(value.text, MARGIN - 4, cy, value.font, COLORS.gold);
  if (spec.metricLabel) {
    const vw = measure(value.text, value.font);
    const lab = fitText(measure, spec.metricLabel.toUpperCase(), inner - vw - 28, disp, 46, 24);
    text(lab.text, MARGIN + vw + 24, cy, lab.font, COLORS.soft);
  }
  if (p.tags) {
    cy += tagsH;
    const t = fitText(measure, p.tags, inner, (s) => font(600, s), 30, 22);
    text(t.text, MARGIN, cy, t.font, COLORS.ink);
  }
  cy += gap;
  const cw = inner / 3;
  stats.forEach((s, i) => {
    const x = MARGIN + (i % 3) * cw;
    const gy = cy + Math.floor(i / 3) * cellH;
    rect(x, gy, cw - 24, 2, COLORS.line);
    const v = fitText(measure, s.value, cw - 32, disp, Math.min(64, Math.round(cellH * 0.5)), 30);
    text(v.text, x, gy + Math.round(cellH * 0.54), v.font, COLORS.ink);
    const l = fitText(measure, s.label, cw - 32, (z) => font(500, z), Math.min(24, Math.round(cellH * 0.23)), 18);
    text(l.text, x, gy + Math.round(cellH * 0.82), l.font, COLORS.mute);
  });
}

export function paintCard(ctx, card, images = {}) {
  ctx.clearRect(0, 0, card.w, card.h);
  ctx.textBaseline = "alphabetic";
  for (const o of card.ops) {
    if (o.op === "rect") { ctx.fillStyle = o.color; ctx.fillRect(o.x, o.y, o.w, o.h); }
    else if (o.op === "img") { if (images[o.name]) ctx.drawImage(images[o.name], o.x, o.y, o.w, o.h); }
    else { ctx.font = o.font; ctx.fillStyle = o.color; ctx.textAlign = o.align; ctx.fillText(o.text, o.x, o.y); }
  }
}
