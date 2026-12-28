// Kart Düellosu — görünüm modeli (saf fonksiyonlar, React'siz → node --test ile sınanır).
// Sunucu otoritedir: burada hiçbir kural/değer hesaplanmaz; yalnız sunucu yanıtı ekran modeline çevrilir.

export const DECK_SIZE = 12;
export const LINEUP_SIZE = 5;
export const CLASS_GROUPS = ["carrier", "finisher", "defense", "system"];
export const RARITIES = ["legend", "star", "starter", "rotation", "bench"];
export const TACTICS = ["pace_space", "zone", "post_up", "switch"];
// Taktik döngüsü (match.py): her taktik bir sonrakini yener. Yalnız ipucu metni için.
export const TACTIC_BEATS = { pace_space: "zone", zone: "post_up", post_up: "switch", switch: "pace_space" };
export const LEVELS = ["easy", "medium", "hard"];
/** Görünen adlar i18n anahtarıyla (hepsi t() ile çevrilir). */
export const CLASS_KEYS = { carrier: "duel_cls_carrier", finisher: "duel_cls_finisher", defense: "duel_cls_defense", system: "duel_cls_system" };
export const TACTIC_KEYS = { pace_space: "duel_tac_pace_space", zone: "duel_tac_zone", post_up: "duel_tac_post_up", switch: "duel_tac_switch" };
export const RARITY_KEYS = { legend: "duel_rar_legend", star: "duel_rar_star", starter: "duel_rar_starter", rotation: "duel_rar_rotation", bench: "duel_rar_bench" };

/** Sunucu kartı → PlayerCard `player` + `game` prop'ları. Takım kısaltması oyun arayüzünde gösterilmez. */
export function toCardProps(card) {
  return {
    player: {
      PLAYER_NAME: card.name, primary_arch: card.primary_arch, SEASON: card.season, POSITION: card.position,
      // overall_score vermiyoruz: rating rozeti yerine nadirlik görünür (PlayerCard game modu)
    },
    game: { off: card.off, dfn: card.dfn, chem: card.chem, rarity: card.rarity, badges: card.badges || [], salary: card.salary },
  };
}

/** Maaş çubuğu: tavan sunucudan gelir (sabit yazılmaz). */
export function salaryBar(cards, cap) {
  const spent = cards.reduce((a, c) => a + (c?.salary || 0), 0);
  const c = Math.max(1, cap || 1);
  return { spent, cap: cap || 0, left: (cap || 0) - spent, pct: Math.min(100, Math.round((spent / c) * 100)), over: spent > (cap || 0) };
}

/** Bir kart eklenebilir mi? (tavan + kalan slotlar için en ucuz kart payı sunucu havuzundan `minSalary` ile) */
export function canAdd(deck, card, cap, minSalary = 0) {
  if (deck.length >= DECK_SIZE) return "full";
  if (deck.some((c) => c.id === card.id)) return "dup";
  if (deck.some((c) => c.player_id === card.player_id)) return "same_player";
  const left = DECK_SIZE - deck.length - 1;
  if (salaryBar(deck, cap).spent + card.salary + left * minSalary > cap) return "over_cap";
  return null;
}

export function deckProblems(deck, cap) {
  const out = [];
  if (deck.length !== DECK_SIZE) out.push("size");
  if (salaryBar(deck, cap).over) out.push("over_cap");
  if (new Set(deck.map((c) => c.player_id)).size !== deck.length) out.push("same_player");
  return out;
}

export function classMix(cards) {
  const m = Object.fromEntries(CLASS_GROUPS.map((g) => [g, 0]));
  for (const c of cards) if (m[c.class_group] != null) m[c.class_group]++;
  return m;
}

/** Deste kurucu filtresi: sınıf grubu, nadirlik, ad araması (aksan/büyük-küçük harf duyarsız). */
const fold = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
export function filterCards(cards, { group = "", rarity = "", q = "" } = {}) {
  const n = fold(q);
  return cards.filter((c) => (!group || c.class_group === group) && (!rarity || c.rarity === rarity) && (!n || fold(c.name).includes(n)));
}

/** Kayıt/yükleme: localStorage'daki deste id listesi güvenli okunur. */
export function parseSavedDeck(raw) {
  try {
    const v = JSON.parse(raw);
    if (v && Array.isArray(v.ids) && v.ids.every((x) => typeof x === "string")) {
      return { ids: v.ids.slice(0, DECK_SIZE), level: LEVELS.includes(v.level) ? v.level : "medium", season: typeof v.season === "string" ? v.season : null };
    }
  } catch { /* bozuk kayıt: yok say */ }
  return null;
}

/** Possession olayı → okunur log satırı ("Hub → Spacer, three, +3"). names: {kartId: ad}. */
export function logLine(ev, names, you = 0, t = null) {
  const nm = (id) => names[id] || "?";
  const who = ev.side === you ? "" : "↘ ";
  const kind = t ? t(ev.three ? "duel_kind_three" : "duel_kind_jumper") : ev.three ? "three" : "jumper";
  if (!ev.pts) return who + (t ? t("duel_log_miss", { shooter: nm(ev.shooter), kind, defender: nm(ev.defender) }) : `${nm(ev.shooter)} misses a ${kind} (${nm(ev.defender)} defends)`);
  const base = ev.passer ? `${nm(ev.passer)} → ${nm(ev.shooter)}` : nm(ev.shooter);
  return who + (t ? t("duel_log_score", { base, kind, pts: ev.pts }) : `${base}, ${kind}, +${ev.pts}`);
}

/** Kart id → ad sözlüğü (kendi deste + açılmış rakip kartlar). */
export function nameMap(view) {
  const m = {};
  for (const c of view.deck || []) m[c.id] = c.name;
  for (const c of view.opp_revealed || []) m[c.id] = c.name;
  return m;
}

/** Yorgunluk göstergesi: sunucu çarpanı (örn. 0.9) → "-10%" ya da null. */
export function fatigueLabel(mult) {
  if (mult == null || mult >= 0.995) return null;
  return `-${Math.round((1 - mult) * 100)}%`;
}

/** Yorgunluk çarpanı: lineup fazında "sonraki çeyrek de oynarsa" (view.fatigue), aksi halde sahadaki gerçek çarpan (view.fatigue_now). */
export function fatigueFor(view, id) {
  return view?.phase === "lineup" ? view?.fatigue?.[id] : view?.fatigue_now?.[id];
}

/** Bağ çizgileri / sinerji listesi: lineup fazında seçilen beşlinin önizlemesi, aksi halde görünümdeki pair_fit (≤3 ikili). */
export function pairsFor(view, preview) {
  const src = view?.phase === "lineup" ? preview?.pair_fit : view?.pair_fit;
  return (src || []).slice(0, 3);
}

/* ── Dokun-seç durum makinesi ────────────────────────────────────────────────
   Lineup fazı: kartlara dokun → beşli seç (en çok 5, yalnız `available`), taktik seç → submit.
   Matchup fazı: kendi savunmacına dokun (sel), sonra rakip hücumcuya dokun → {assign} hamlesi.
   Aynı reducer masaüstü tıklama ve mobil dokunuş için ortaktır; sürükle-bırak `drop` aksiyonuyla aynı hamleyi üretir. */
export const initialSelect = () => ({ picked: [], tactic: null, sel: null });

export function selectReducer(state, action, view) {
  const avail = new Set(view?.available || []);
  switch (action.type) {
    case "reset": return { state: initialSelect(), move: null };
    case "toggle": {
      if (view?.phase !== "lineup" || view?.submitted || !avail.has(action.id)) return { state, move: null };
      const has = state.picked.includes(action.id);
      if (!has && state.picked.length >= LINEUP_SIZE) return { state, move: null };
      return { state: { ...state, picked: has ? state.picked.filter((x) => x !== action.id) : [...state.picked, action.id] }, move: null };
    }
    case "tactic":
      return TACTICS.includes(action.tactic) ? { state: { ...state, tactic: action.tactic }, move: null } : { state, move: null };
    case "submit": {
      if (!canSubmit(state, view)) return { state, move: null };
      return { state, move: { type: "lineup", lineup: state.picked, tactic: state.tactic } };
    }
    case "pickDefender": {
      const m = view?.matchup;
      if (view?.phase !== "matchup" || !m?.your_turn || !openDefenders(view).includes(action.id)) return { state, move: null };
      return { state: { ...state, sel: state.sel === action.id ? null : action.id }, move: null };
    }
    case "pickAttacker": {
      if (!state.sel || !openAttackers(view).includes(action.id)) return { state, move: null };
      return { state: { ...state, sel: null }, move: { type: "assign", defender: state.sel, attacker: action.id } };
    }
    case "drop": { // masaüstü sürükle-bırak: aynı hamle, tek adımda
      const m = view?.matchup;
      if (view?.phase !== "matchup" || !m?.your_turn) return { state, move: null };
      if (!openDefenders(view).includes(action.defender) || !openAttackers(view).includes(action.attacker)) return { state, move: null };
      return { state: { ...state, sel: null }, move: { type: "assign", defender: action.defender, attacker: action.attacker } };
    }
    default: return { state, move: null };
  }
}

export function canSubmit(state, view) {
  return view?.phase === "lineup" && !view?.submitted && state.picked.length === LINEUP_SIZE && !!state.tactic;
}

/** Eşleşme fazı: henüz atanmamış rakip hücumcular / benim boştaki savunmacılarım. */
export function openAttackers(view) {
  const pairs = view?.matchup?.pairs?.[view.you] || {};
  return (view?.opp_lineup || []).filter((a) => !(a in pairs));
}
export function openDefenders(view) {
  const used = new Set(Object.values(view?.matchup?.pairs?.[view.you] || {}));
  return (view?.lineup || []).filter((d) => !used.has(d));
}
/** Gravity kilitli eşleşme mi? (locked: [[savunanTaraf, hücumcuId]]) */
export function isLocked(view, attackerId) {
  return (view?.matchup?.locked || []).some(([d, a]) => d === view.you && a === attackerId);
}

/** Sahadaki "ne yapmalıyım" başlığı için ekran durumu. */
export function stageOf(view) {
  if (!view) return "none";
  if (view.phase === "done") return "done";
  if (view.phase === "lineup") return view.submitted ? "waiting" : "lineup";
  if (view.phase === "matchup") return view.matchup?.your_turn ? "matchup" : "waiting";
  return "waiting";
}

/** Çeyrek sonu kartı: son çeyrek özeti (quarters[-1]) — sunucu alanları olduğu gibi. */
export function lastQuarter(view) {
  const q = view?.quarters || [];
  return q.length ? q[q.length - 1] : null;
}

/** Maç sonu: kazanan etiketi + sayı farkı. */
export function resultOf(view) {
  if (!view || view.phase !== "done") return null;
  const [a, b] = view.score;
  return { won: view.winner === view.you, diff: a - b, you: a, opp: b, seed: view.seed || null };
}

/** Bağ etiketlerini çakışmasız yerleştir: her ikilinin yayı (a→b, y, lift) üzerinde t∈{.5,.3,.7,.18,.82} noktalarını dener;
 *  önceki etiketle yatayda <minDx ve dikeyde <minDy ise sıradaki t'ye geçer. Saf fonksiyon (ölçülen konumlardan). */
export function labelPlacements(pairs, pos, { minDx = 56, minDy = 15, ts = [0.5, 0.3, 0.7, 0.18, 0.82] } = {}) {
  const placed = [];
  const out = [];
  for (const p of pairs) {
    const a = pos[p.a], b = pos[p.b];
    if (!a || !b) continue;
    const y0 = a.y + 2, lift = 9 + Math.abs(a.x - b.x) * 0.06, cx = (a.x + b.x) / 2, cy = y0 - lift;
    const at = (t) => ({ x: (1 - t) ** 2 * a.x + 2 * (1 - t) * t * cx + t ** 2 * b.x, y: (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y0 });
    let pick = null;
    for (const t of ts) {
      const q = at(t);
      if (!placed.some((o) => Math.abs(o.x - q.x) < minDx && Math.abs(o.y - q.y) < minDy)) { pick = q; break; }
    }
    if (!pick) { // hepsi doluysa dikey kaydır
      const q = at(0.5); let k = 1;
      while (placed.some((o) => Math.abs(o.x - q.x) < minDx && Math.abs(o.y - (q.y - k * minDy)) < minDy)) k++;
      pick = { x: q.x, y: q.y - k * minDy };
    }
    placed.push(pick);
    out.push({ pair: p, x: pick.x, y: pick.y, y0, cx, cy, a, b });
  }
  return out;
}

/** Online oda: destesini sunucuya gönderme mesajı (kart id'leri; içerik sunucuda doğrulanır). */
export const deckMessage = (ids) => ({ t: "action", v: { type: "deck", cards: ids } });
/** Online oda: hamle mesajı. */
export const moveMessage = (move) => ({ t: "action", v: move });

/** Online maç üst şeridi: hamle sayacı + AI rozetleri (sunucu room meta'sından). */
export function onlineBanner(view, msLeft) {
  const r = view?.room || {};
  const secs = msLeft == null ? null : Math.max(0, Math.ceil(msLeft / 1000));
  return {
    secs: view?.phase === "done" ? null : secs,
    mine: !!r.my_deadline,                       // sayaç benim bekleyen hamlem için mi
    oppAi: !!r.opp_ai, youAi: !!r.you_ai,
    oppName: r.opponent?.name || "",
    oppOnline: r.opponent?.connected !== false,
  };
}

/** Çevrimiçi rakip: sunucunun uydurma takım kimliği (`room.opponent.team`) + oyuncu adı → MatchBoard `opponent`. */
export function oppFor(view) {
  const o = view?.room?.opponent;
  return o ? { ...(o.team || {}), name: o.name } : { name: "" };
}

/** Dereceli maç sonu: puan farkı etiketi ("+14" / "−12") + yeni puan; sunucu henüz yazmadıysa null. */
export function ratingChange(view) {
  const r = view?.room?.rating;
  if (!r || typeof r.delta !== "number") return null;
  return { label: r.delta > 0 ? `+${r.delta}` : r.delta < 0 ? `\u2212${Math.abs(r.delta)}` : "\u00b10", after: r.after, up: r.delta > 0, down: r.delta < 0 };
}

/** Kuyruk bekleme süresi "m:ss". */
export function waitLabel(secs) {
  const s = Math.max(0, Math.floor(secs || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Kuyruk durumundan eşleşme penceresi (sunucu `window` verir; sonsuz = null/Infinity). */
export function windowLabel(w) { return w == null || !Number.isFinite(w) ? "any" : `\u00b1${w}`; }

/** Cup: yarı final/final etiket anahtarı + kullanıcıya gösterilecek aşama özeti. */
export const cupStageKey = (id) => (id === "F" ? "duel_cup_final" : "duel_cup_semi");
export function cupSummary(view) {
  const c = view?.cup;
  if (!c) return null;
  const done = c.bracket.filter((m) => m.done).length;
  const live = c.bracket.filter((m) => m.live).map((m) => m.id);
  return { done, total: c.bracket.length, live, champion: c.champion_pid || null, seedYou: c.seed_you, players: c.players, spectator: view.role === "spectator" };
}

/** Merdiven basamak durumu: "done" (geçildi) | "current" (sıradaki) | "locked". unlocked = açılan en yüksek basamak indeksi, completed = hepsi bitti. */
export function rungState(rung, unlocked, completed = false) {
  if (completed || rung < unlocked) return "done";
  return rung === unlocked ? "current" : "locked";
}

/** Misafir merdiven ilerlemesi (localStorage metni) → {seed, unlocked}; bozuk/eksikse null. */
export function parseGuestLadder(raw) {
  try {
    const v = JSON.parse(raw);
    if (v && /^[a-z0-9]{6,24}$/.test(v.seed) && Number.isInteger(v.unlocked) && v.unlocked >= 0 && v.unlocked <= 10) return { seed: v.seed, unlocked: v.unlocked };
  } catch { /* bozuk */ }
  return null;
}

/** Günlük sonuç satırı için biçim ("+12" / "−5" / "±0"). */
export const marginLabel = (d) => (d > 0 ? `+${d}` : d < 0 ? `\u2212${Math.abs(d)}` : "\u00b10");
