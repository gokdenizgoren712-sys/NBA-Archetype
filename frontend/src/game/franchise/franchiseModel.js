// Franchise Roguelike — görünüm modeli (saf fonksiyonlar, React'siz → node --test). Sunucu otoritedir: burada sonuç/kural hesaplanmaz,
// yalnız sunucu yanıtı ekran modeline çevrilir.

export const SEASONS_DEFAULT = 5;
export const STARTERS = 5;
export const ROSTER = 8;
export const TACTICS = ["pace_space", "zone", "post_up", "switch"];
export const TACTIC_LABEL = { pace_space: "Pace & Space", zone: "Zone", post_up: "Post-up", switch: "Switch" };
export const TACTIC_BEATS = { pace_space: "zone", zone: "post_up", post_up: "switch", switch: "pace_space" };   // dairesel taktik üstünlüğü (yalnız ipucu metni)
export const ROUND_LABEL = ["Round 1", "Round 2", "Conference finals", "Finals"];
export const AGING_LABEL = { real: "Real next season", curve: "Projected", retired: "Retired" };
export const PHASE_LABEL = { draft: "Draft", roster: "Roster", regular: "Regular season", playoffs: "Playoffs", season_end: "Season review", finished: "Run complete" };

/** Playoff sonucu → okunur etiket (sezon özeti: {made_playoffs, rounds_won, title}). */
export function resultLabel(h) {
  if (!h) return "";
  if (h.title) return "Champions";
  if (!h.made_playoffs) return "Missed playoffs";
  return ["Lost in round 1", "Lost in round 2", "Lost in conference finals", "Lost in the finals"][Math.min(3, h.rounds_won)];
}

/** 5 sezonluk koşu haritası: her sezon done | current | future + sonuç (kayıt, puan, etiket, şampiyonluk). */
export function seasonMap(view) {
  const total = view?.seasons || SEASONS_DEFAULT;
  const hist = view?.history || [];
  return Array.from({ length: total }, (_, i) => {
    const n = i + 1;
    const h = hist.find((x) => x.season === n);
    if (h) return { season: n, status: "done", record: h.record, points: h.points, label: resultLabel(h), title: h.title, champion: h.champion_name };
    return { season: n, status: view?.season === n && view?.phase !== "finished" ? "current" : "future" };
  });
}

/** Toplam skor satırları: sezon dökümü + toplam (koşu sonu ekranı). */
export function runSummary(view) {
  const rows = (view?.history || []).map((h) => ({ season: h.season, record: `${h.record[0]}–${h.record[1]}`, label: resultLabel(h), points: h.points, title: h.title }));
  return { rows, total: view?.score || 0, titles: rows.filter((r) => r.title).length };
}

/** Standings gösterimi: sunucu sırası korunur (galibiyet, güç); sıra no + "GB" (lidere fark) + kendi takım vurgusu + playoff çizgisi (ilk 16). */
export function standingsRows(standings, cut = 16) {
  if (!standings?.length) return [];
  const lead = standings[0];
  return standings.map((s, i) => ({ ...s, rank: i + 1, gb: ((lead.w - s.w) + (s.l - lead.l)) / 2, playoff: i < cut, line: i === cut - 1 }));
}

/** Son blok özeti: "7–3" + kısa liste ([{day, opp, won, pts}]). */
export function blockSummary(block, names = {}) {
  const w = (block || []).filter((g) => g.won).length;
  return { record: `${w}–${(block || []).length - w}`, games: (block || []).map((g) => ({ day: g.day, won: g.won, line: `${g.won ? "W" : "L"} ${g.pts[0]}–${g.pts[1]} vs ${names[g.opp] || `#${g.opp}`}` })) };
}

/** İlerleme: oynanan gün / toplam. */
export const progressPct = (view) => (view?.games ? Math.round((view.day / view.games) * 100) : 0);

/** Takım kimliği sözlüğü (standings'ten): id → {name, short, colors, badge}. */
export function teamMap(view) {
  return Object.fromEntries((view?.standings || []).map((s) => [s.team, s]));
}

/** Playoff ağacı sütunları: oynanan turlar (sonuçlu), mevcut tur (bekleyen çiftler), gelecek turlar (boş). İlk tur sırası sunucudan. */
export function bracketColumns(po) {
  if (!po) return [];
  const played = po.rounds || [];
  const cols = played.map((r) => ({ round: r.round, status: "done", series: r.series }));
  let alive = po.bracket || [];
  let rd = po.round;
  if (!po.out && alive.length > 1 && !played.some((r) => r.round === rd)) {
    cols.push({ round: rd, status: "current", series: Array.from({ length: alive.length / 2 }, (_, k) => ({ a: alive[2 * k], b: alive[2 * k + 1], winner: null })) });
    alive = Array(alive.length / 2).fill(null); rd += 1;
  }
  while (cols.length < 4) {
    const last = cols[cols.length - 1];
    const n = last ? last.series.length / 2 : 8;
    if (n < 1) break;
    cols.push({ round: (last?.round || 0) + 1, status: "future", series: Array.from({ length: n }, () => ({ a: null, b: null, winner: null })) });
  }
  return cols;
}

/** Oyuncunun en son serisi (sonuç ekranı): {opp, won, wins:[ben, rakip], games}. */
export function userSeries(po) {
  const rounds = po?.rounds || [];
  for (let i = rounds.length - 1; i >= 0; i--) {
    const s = rounds[i].series.find((x) => x.user);
    if (s) {
      const meFirst = s.a === 0;
      return { round: rounds[i].round, opp: meFirst ? s.b : s.a, won: s.winner === 0, wins: meFirst ? s.wins : [s.wins[1], s.wins[0]], games: s.games || [] };
    }
  }
  return null;
}

/* ── Draft durum makinesi: çevir → seç ────────────────────────────────────────── */
export const initialDraft = () => ({ flipped: null });
export function draftReducer(state, action, view) {
  const ids = (view?.draft?.candidates || []).map((c) => c.card.id);
  switch (action.type) {
    case "flip": return { state: { flipped: ids.includes(action.id) ? (state.flipped === action.id ? null : action.id) : state.flipped }, move: null };
    case "pick": return ids.includes(action.id) && view.phase === "draft" ? { state, move: { type: "draft_pick", id: action.id } } : { state, move: null };
    default: return { state, move: null };
  }
}

/* ── Kadro tahtası: dokun-seç / sürükle-bırak yer değiştirme + bırakma ────────────────────────────────
   order = sahip olunan tüm kartlar sıralı (ilk 5 starter, sonraki 3 yedek, fazlası); released = bırakılacaklar. */
export const initialBoard = (view) => ({ order: (view?.roster || []).map((c) => c.id), released: [], sel: null });
export function keptOf(state) { return state.order.filter((id) => !state.released.includes(id)); }

export function boardReducer(state, action) {
  switch (action.type) {
    case "tap": {                                               // dokun-seç: ilk dokunuş seçer, ikincisi yer değiştirir (aynı karta tekrar = seçimi kaldır)
      if (state.sel == null) return { ...state, sel: action.id };
      if (state.sel === action.id) return { ...state, sel: null };
      return { ...swap(state, state.sel, action.id), sel: null };
    }
    case "swap": return { ...swap(state, action.a, action.b), sel: null };            // masaüstü sürükle-bırak
    case "release": {                                           // seçili kartı bırak / geri al
      const id = action.id ?? state.sel;
      if (id == null) return state;
      const released = state.released.includes(id) ? state.released.filter((x) => x !== id) : [...state.released, id];
      return { ...state, released, sel: null };
    }
    case "reset": return initialBoard(action.view);
    default: return state;
  }
}
function swap(state, a, b) {
  const kept = keptOf(state), ia = kept.indexOf(a), ib = kept.indexOf(b);
  if (ia < 0 || ib < 0) return state;                           // bırakılmış kartlar yer değiştirmez
  const order = state.order.slice();
  const pa = order.indexOf(a), pb = order.indexOf(b);
  [order[pa], order[pb]] = [order[pb], order[pa]];
  return { ...state, order };
}

/** Tahta yerleşimi: ilk 5 starter, KALANI yedek (yeni draft edilen kart yedeğe girer); tepsi yalnız kullanıcının bıraktıkları (kendiliğinden dolmaz). */
export function boardLayout(state) {
  const kept = keptOf(state);
  return { starters: kept.slice(0, STARTERS), bench: kept.slice(STARTERS), tray: state.released.slice() };
}

/** Kadro onayı kontrolü: 5–8 kart, tavan (API'den). Döner: {kept, spent, over, problems:[], ok}. */
export function boardCheck(state, cards, cap) {
  const byId = Object.fromEntries(cards.map((c) => [c.id, c]));
  const kept = keptOf(state);
  const spent = kept.reduce((a, id) => a + (byId[id]?.salary || 0), 0);
  const problems = [];
  if (kept.length < STARTERS) problems.push("too_few");
  if (kept.length > ROSTER) problems.push("too_many");
  if (spent > cap) problems.push("over_cap");
  return { kept, spent, left: cap - spent, pct: Math.min(100, Math.round((spent / Math.max(1, cap)) * 100)), problems, ok: problems.length === 0 };
}

/* ── Yerel kayıt: devam eden koşu (try/catch'li, bozuk kayıt yok sayılır) ───────────────────────────────── */
export function parseSavedRun(raw) {
  try {
    const v = JSON.parse(raw);
    if (v && typeof v.run_id === "string" && typeof v.token === "string") return { run_id: v.run_id, token: v.token };
  } catch { /* bozuk kayıt */ }
  return null;
}

/** Sezon sonu yaşlanma satırı → etiket + değişim özeti. */
export function agingRow(r) {
  const b = r.before, a = r.after;
  const d = a ? { off: a.off - b.off, dfn: a.dfn - b.dfn, chem: a.chem - b.chem, salary: a.salary - b.salary } : null;
  return { ...r, label: AGING_LABEL[r.how] || r.how, delta: d, name: b.name };
}
