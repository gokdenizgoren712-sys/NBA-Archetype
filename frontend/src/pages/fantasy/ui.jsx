// Fantezi ortak bileşenleri — tasarımın C1 "Shared components" sayfası.
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import PaIcon from "../../components/shell/PaIcon";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich.jsx";
import { fz } from "./fantasyApi";
import { FORMATS, PROJECTIONS, useFantasy } from "./useFantasy";

export const GOOD = "var(--good)";
export const BAD = "var(--danger)";
const MUTED = "var(--text-muted)";
const tint = (c, pct) => `color-mix(in srgb, ${c} ${pct}%, transparent)`;

// Çizgi simgeler (24 kare, 1,5 çizgi, yuvarlak uç) — metin karakteri/emoji yerine. PaIcon setinde olmayanlar.
const LINE = {
  right: "M4 12h15M13 6l6 6-6 6", left: "M20 12H5M11 6l-6 6 6 6",
  chat: "M4 5.5h16v10.5H10l-4.5 3.5V16H4z", more: "M5 12h.01M12 12h.01M19 12h.01",
};
export function LineIcon({ name, size = 16, style }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={size <= 16 ? 2 : 1.5}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flexShrink: 0, verticalAlign: "-0.125em", ...style }}>
      <path d={LINE[name]} />
    </svg>
  );
}

export const sgn = (v, nd = 1) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.abs(v).toFixed(nd)}`);
export const fmt1 = (v, nd = 1) => (v == null ? "–" : Number(v).toFixed(nd));
export const pct = (v) => (v == null ? "–" : `${Math.round(v * 100)}%`);
// TR: "3." (sıra sayısı eki); EN: 1st/2nd/3rd.
export function ordinal(n, lang = "en") {
  if (lang === "tr") return `${n}.`;
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return `${n}${s[(v - 20) % 10] || s[v] || s[0]}`;
}

// ── Çipler ────────────────────────────────────────────────────────────────
export function ArchChip({ arch }) {
  if (!arch) return null;
  return <span className="fz-arch"><i style={{ background: ARCHETYPE_COLOR[arch] || MUTED }} />{arch}</span>;
}

export const FLAGS = {
  rookie: {}, new_team: {}, injury_risk: { bad: true }, limited_history: {}, age_decline: {}, unknown_position: {},
  rising: { good: true }, steady: { quiet: true }, declining: { bad: true },
};
// Metinler sözlükte: fz.flag.<anahtar>.l / .d (çağıran t'yi verir).
export const flagL = (t, k) => t(`fz.flag.${k}.l`);
export const flagD = (t, k) => t(`fz.flag.${k}.d`);
/** Genel "Projeksiyon" seçici: üç bakış (PROJECTIONS). Harman = %25 simülasyon + %75 model. Metin: fz.proj.<k>.l/.d */
export const projL = (t, k) => t(`fz.proj.${k}.l`);
export const projD = (t, k) => t(`fz.proj.${k}.d`);
// Seçicinin işe yaradığı sayfalar: sezon simülatörü, takas ve Bu hafta zaten her zaman takım simülasyonunda çalışır.
const PROJECTION_PAGES = /\/fantasy\/(rankings|player\/|draft-plan|mock|assistant)/;

export function FlagChips({ flags = [] }) {
  const { t } = useLang();
  return flags.filter((f) => FLAGS[f] && !FLAGS[f].quiet).map((f) => (
    <span key={f} className={`fz-flag${FLAGS[f].bad ? " bad" : FLAGS[f].good ? " good" : ""}`} title={flagD(t, f)}>{flagL(t, f)}</span>
  ));
}

export function PlayerMeta({ p, gap = false }) {
  const { t } = useLang();
  const pos = p.eligible?.length ? p.eligible.join(",") : t("fz.util");
  return (
    <div className="fz-pmeta">
      <span className="tp" lang="en">{p.team} · {pos}</span>
      <ArchChip arch={p.archetype} />
      <FlagChips flags={p.flags} />
      {gap && p.sim_delta != null && (
        <span className={`fz-flag ${p.sim_delta > 0 ? "good" : "bad"}`}
          title={t("fz.sim_vs", { sim: fmt1(p.fp_sim), model: fmt1(p.fp_model) })}>
          {t("fz.sim_chip", { d: sgn(p.sim_delta) })}
        </span>
      )}
    </div>
  );
}

// ── Çubuklar ──────────────────────────────────────────────────────────────
/** −3…+3 SD'ye ölçeklenmiş dolgu: {left, width, color}. TO önceden çevrilmiş (sağ = iyi). */
export function barGeom(z) {
  const w = Math.min(Math.abs(z || 0) / 3, 1) * 50;
  return { left: `${z >= 0 ? 50 : 50 - w}%`, width: `${w}%`, background: z >= 0 ? GOOD : BAD };
}

export function CatBar({ cat, z, dim = false, sm = false, label, extra }) {
  return (
    <div className="fz-cbar" style={{ opacity: dim ? 0.35 : 1, ...(extra ? { gridTemplateColumns: "40px minmax(0,1fr) 40px 40px" } : {}) }}>
      <span className="c">{cat}</span>
      <div className={`fz-track${sm ? " sm" : ""}`}><span className="zero" /><span className="fill" style={barGeom(z)} /></div>
      <span className="v">{label ?? sgn(z)}</span>
      {extra != null && <span className="fz-meta" style={{ textAlign: "right" }}>{extra}</span>}
    </div>
  );
}

export function MiniCat({ z, dim = false }) {
  return (
    <div className="fz-mini" style={{ opacity: dim ? 0.35 : 1 }}>
      <span className="t">{z == null ? "–" : sgn(z)}</span>
      <div className="tr"><span className="zero" /><span className="fill" style={z == null ? {} : barGeom(z)} /></div>
    </div>
  );
}

/** Olasılığı (0..1) −3…+3 çubuğuna çevir: 50% = sıfır, 97.7% ≈ +2. Etiket yüzde. */
export function ProbBar({ cat, p, dim, sm, extra }) {
  const z = p == null ? 0 : Math.max(-3, Math.min(3, (p - 0.5) * 6));
  return <CatBar cat={cat} z={z} dim={dim} sm={sm} label={pct(p)} extra={extra} />;
}

export function RangeBar({ lo, hi, v, min, max, lg = false, title }) {
  const m = (x) => `${Math.max(0, Math.min(100, ((x - min) / (max - min || 1)) * 100))}%`;
  if (v == null) return <div className={`fz-range${lg ? " lg" : ""}`} />;
  const L = m(lo ?? v), R = m(hi ?? v);
  return (
    <div className={`fz-range${lg ? " lg" : ""}`} title={title}>
      <span className="band" style={{ left: L, width: `calc(${R} - ${L})` }} />
      <span className="mark" style={{ left: m(v) }} />
    </div>
  );
}

/** Kalma olasılığı: ≥65 yeşil · 35–64 nötr · <35 kırmızı. */
export function Meter({ p, width = 52 }) {
  const v = Math.round((p ?? 0) * 100);
  const c = v >= 65 ? GOOD : v >= 35 ? MUTED : BAD;
  const tc = v >= 65 ? GOOD : v >= 35 ? "var(--text-primary)" : BAD;
  return (
    <div className="fz-meter">
      <div className="tr" style={{ width }}><div style={{ width: `${v}%`, background: c }} /></div>
      <span className="t" style={{ color: tc }}>{p == null ? "–" : `${v}%`}</span>
    </div>
  );
}

/** Küçük (i) düğmesi: üzerine gelince / odaklanınca / tıklayınca kısa açıklama. Terimleri bilmeyen kullanıcı için. */
// Ipucu ekran dışına taşarsa karşı yana çevirir (DOM'u doğrudan ayarlar: ek çizim gerektirmez).
const placeTip = (pref) => (el) => {
  if (!el) return;
  const side = (x) => { el.style.left = x === "left" ? "0" : "auto"; el.style.right = x === "left" ? "auto" : "0"; };
  side(pref);
  const r = el.getBoundingClientRect();
  const box = el.closest(".fz-page")?.getBoundingClientRect();           // yan menü / kaydırma alanı içinde kal
  const lo = Math.max(box ? box.left : 0, 0) + 8, hi = Math.min(box ? box.right : window.innerWidth, window.innerWidth) - 8;
  if (r.left < lo) side("left"); else if (r.right > hi) side("right");
};

export function InfoTip({ title, children, label, align = "right" }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  const ref = useOutside(open, close);
  return (
    <span ref={ref} className="fz-infowrap" onMouseEnter={() => setOpen(true)} onMouseLeave={close}>
      <button type="button" className="fz-info" aria-label={label ?? t("fz.info.what")} aria-expanded={open} onFocus={() => setOpen(true)}
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}>i</button>
      {open && (
        <span className="fz-tip" role="tooltip" ref={placeTip(align)}>
          {title && <span className="fz-tip-t">{title}</span>}
          {children}
        </span>
      )}
    </span>
  );
}

export function TierHeader({ label, drop }) {
  return (
    <div className="fz-tier"><span className="l">{label}</span><span className="rule" />{drop && <span className="fz-meta">{drop}</span>}</div>
  );
}

/** Fikstür hücresi. Mod: g (maç) · b2b · light. Noktalı alt çizgi = tarihsiz Cup maçı içerir. */
export function heatStyle(n, mode) {
  if (mode === "g") {
    return {
      background: n <= 2 ? tint(BAD, 20) : n < 3.5 ? "var(--raised)" : n < 4.5 ? tint(GOOD, 16) : tint(GOOD, 33),
      color: n <= 2 ? BAD : n < 3.5 ? MUTED : n < 4.5 ? GOOD : "var(--text-primary)",
    };
  }
  if (mode === "b2b") return { background: n === 0 ? "var(--panel)" : n === 1 ? "var(--raised)" : tint(BAD, 20), color: n === 0 ? MUTED : n === 1 ? "var(--text-primary)" : BAD };
  return { background: n === 0 ? "var(--panel)" : n === 1 ? "var(--raised)" : tint(GOOD, 16), color: n === 0 ? MUTED : n === 1 ? "var(--text-primary)" : GOOD };
}

export function HeatCell({ w, mode = "g", height }) {
  const { t } = useLang();
  const n = mode === "g" ? w.games_expected : mode === "b2b" ? w.back_to_backs : w.light_day_games;
  const pending = mode === "g" && (w.pending_expected || 0) > 0.01;
  const txt = mode === "g" ? (pending ? n.toFixed(1) : String(Math.round(n))) : n === 0 ? "–" : String(n);
  return (
    <div className={`fz-heat${pending ? " dotted" : ""}`} style={{ ...heatStyle(n, mode), ...(height ? { height } : {}) }}
      title={pending ? t("fz.heat_cup") : undefined}>
      {txt}
      {mode === "g" && w.back_to_backs > 0 && <span className="b2b"><i /><i /></span>}
    </div>
  );
}

// ── Durumlar ──────────────────────────────────────────────────────────────
export function SkeletonList({ rows = 8, height = 52 }) {
  const { t } = useLang();
  return (
    <div aria-busy="true" aria-label={t("fz.loading")}>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="fz-row" style={{ display: "grid", gridTemplateColumns: "36px minmax(0,1fr) 60px", gap: 12, alignItems: "center", height }}>
          <span className="fz-skel" style={{ height: 12 }} />
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span className="fz-skel" style={{ width: 180, height: 12 }} />
            <span className="fz-skel" style={{ width: 120, height: 10 }} />
          </div>
          <span className="fz-skel" style={{ height: 14 }} />
        </div>
      ))}
    </div>
  );
}

// Bu bakışta/formatta önerilerimiz gerçek sezonlarda sınanmadıysa (API `validation`) — öneri yine verilir, yalnız güven söylenir.
// Sakin ton (nötr nokta), ilk ekranda görünür; Simülasyon/Harman'dayken "Switch to Model" eylemi vardır. Bakış başına, kapatılmaz.
export function ValidationNotice({ v, compact = false }) {
  const f = useFantasy();
  const { t } = useLang();
  const { pathname } = useLocation();
  if (!v || v.status === "validated") return null;
  const canSwitch = f.simAvailable && f.projection !== "model" && PROJECTION_PAGES.test(pathname);
  return (
    <div className="fz-notice" role="note" style={{ alignItems: "flex-start", padding: compact ? "8px 10px" : "10px 12px", flexWrap: "wrap" }}>
      <span className="dot" style={{ marginTop: 6, flexShrink: 0, background: MUTED }} />
      <span style={{ display: "flex", flexDirection: "column", gap: 2, flex: "1 1 260px", minWidth: 0 }}>
        <span style={{ fontWeight: 600 }}>{v.title}</span>
        {!compact && <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{v.body}</span>}
      </span>
      {canSwitch && <button type="button" className="fz-btn sm" onClick={() => f.setProjection("model")}>{t("fz.switch_model")}</button>}
    </div>
  );
}

/** Sayfanın hangi bakışı gösterdiğini başlığın yanında söyler (çubuktaki seçici kolay gözden kaçar). Simülasyon yoksa hiçbir şey çizmez. */
export function ProjectionTag() {
  const f = useFantasy();
  const { t } = useLang();
  if (!f.simAvailable) return null;
  return (
    <span className="fz-projtag">
      <span className="fz-meta">{t("fz.projection")}</span>
      <span className="fz-seg sm" role="group" aria-label={t("fz.projection_view")}>
        {PROJECTIONS.map((k) => (
          <button key={k} type="button" aria-pressed={f.projection === k} className={f.projection === k ? "on" : ""} onClick={() => f.setProjection(k)}>{projL(t, k)}</button>
        ))}
      </span>
      <InfoTip label={t("fz.proj_which")} title={t("fz.proj_title", { name: projL(t, f.projection) })}>
        <p>{projD(t, f.projection)}</p>
        <p>{t("fz.proj_menu_note")}</p>
        <p><Link to={`/basketball/fantasy/methodology${f.query}`}>{t("fz.proj_how")}</Link></p>
      </InfoTip>
    </span>
  );
}

/** İstek `ms`'den uzun sürdüyse true: takım simülasyonu sunucu yeniden başlayınca ~13 sn ısınır. */
function useSlow(active, ms = 3000) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) return undefined;
    const t = setTimeout(() => setSlow(true), ms);
    return () => { clearTimeout(t); setSlow(false); };
  }, [active, ms]);
  return active && slow;
}
export function WarmupNote({ active }) {
  const { t } = useLang();
  const slow = useSlow(active);
  if (!active || !slow) return null;
  return <span className="fz-meta" role="status" style={{ lineHeight: 1.5 }}>{t("fz.warmup")}</span>;
}

/** Takvimli araçlar (Simulator, Trade, This week) her zaman takım simülasyonunda koşar; `legacy` = yedek motor. */
export function TeamSimLabel({ engine, onRetry }) {
  const { t } = useLang();
  if (!engine) return null;
  return (
    <span className="fz-projtag">
      {engine === "legacy"
        ? <span className="fz-flag bad">{t("fz.ts.simpler")}</span>
        : <span className="fz-flag">{t("fz.ts.team_sim")}</span>}
      <InfoTip label={t("fz.ts.about")} title={t("fz.ts.team_sim")} align="left">
        <p>{t("fz.ts.p1")}</p>
        <p>{t("fz.ts.p2")}</p>
        <p><Link to="/basketball/fantasy/methodology">{t("fz.ts.how")}</Link></p>
      </InfoTip>
      {engine === "legacy" && (
        <span className="fz-meta" role="status">
          {t("fz.ts.fallback")}
          {onRetry && <> <button type="button" className="fz-link" onClick={onRetry}>{t("ui.try_again")}</button></>}
        </span>
      )}
    </span>
  );
}

export function ErrorNote({ error, onRetry, what }) {
  const { t } = useLang();
  return (
    <div className="fz-state" role="alert">
      <span className="t err">{t("fz.err.title", { what: what ?? t("fz.what.projections") })}</span>
      <span className="b">{error?.message || t("fz.err.no_answer")}</span>
      {onRetry && <button className="fz-link" onClick={onRetry}>{t("ui.try_again")}</button>}
    </div>
  );
}

export function SignInPrompt({ text, next = null }) {
  const navigate = useNavigate();
  const { t } = useLang();
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
      <span className="fz-sub" style={{ flex: 1, fontSize: 13 }}>{text ?? t("fz.signin.text")}</span>
      <button className="fz-btn sm" onClick={() => navigate(next ? `/login?next=${encodeURIComponent(next)}` : "/login")}>{t("fz.sign_in")}</button>
    </div>
  );
}

// ── Format çubuğu ─────────────────────────────────────────────────────────
function useOutside(open, close) {
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) close(); };
    const k = (e) => e.key === "Escape" && close();
    document.addEventListener("mousedown", h);
    document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, [open, close]);
  return ref;
}

export function seasonStatus(meta, t, fmtDate) {
  if (!meta) return "";
  const short = (d) => fmtDate(d, { month: "short", day: "numeric" });
  const opening = new Date(`${meta.opening_night}T00:00:00`);
  const now = new Date();
  if (now >= opening) {
    const week = Math.max(1, Math.floor((now - opening) / 6048e5) + 1);
    const through = meta.inseason_as_of ? short(new Date(`${meta.inseason_as_of}T00:00:00`)) : null;
    return `${t("fz.season.in", { week })}${through ? t("fz.season.through", { date: through }) : ""}`;
  }
  const built = meta.built_at ? new Date(meta.built_at) : null;
  return `${t("fz.season.pre")}${built ? t("fz.season.proj", { date: short(built) }) : ""}`;
}

function FormatMenu({ onPick, onCustom }) {
  const f = useFantasy();
  const { t } = useLang();
  return (
    <div className="fz-pop" role="menu">
      {FORMATS.map((o) => {
        const on = !f.isCustom && f.f === o.k;
        return (
          <button key={o.k} role="menuitemradio" aria-checked={on} className={`fz-pop-item${on ? " on" : ""}`} onClick={() => onPick(o.k)}>
            <span className="t">{t(`fz.fmt.${o.k}.label`)}{on && <span className="cur">{t("fz.current")}</span>}</span>
            <span className="d">{t(`fz.fmt.${o.k}.d`)}</span>
          </button>
        );
      })}
      <div className="fz-pop-sep" />
      <button className="fz-pop-item" style={{ minHeight: 40 }} onClick={onCustom}>
        <span style={{ fontSize: 14 }}>{f.isCustom ? t("fz.fmt.edit", { name: f.fmtInfo.label }) : t("fz.fmt.custom_open")}</span>
      </button>
    </div>
  );
}

function ProjectionMenu({ onPick }) {
  const f = useFantasy();
  const { t } = useLang();
  return (
    <div className="fz-pop" role="menu">
      {PROJECTIONS.map((k) => (
        <button key={k} role="menuitemradio" aria-checked={f.projection === k} className={`fz-pop-item${f.projection === k ? " on" : ""}`} onClick={() => onPick(k)}>
          <span className="t">{projL(t, k)}{f.projection === k && <span className="cur">{t("fz.current")}</span>}</span>
          <span className="d">{projD(t, k)}</span>
        </button>
      ))}
    </div>
  );
}

function Pop({ label, value, txt, chevron = true, children, name }) {
  const [open, setOpen] = useState(false);
  const ref = useOutside(open, () => setOpen(false));
  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button className="fz-pill" aria-haspopup="true" aria-expanded={open} onClick={() => setOpen((o) => !o)} aria-label={name}>
        <span className="k">{label}</span><span className={`v${txt ? " txt" : ""}`}>{value}</span>
        {chevron && <PaIcon name="chevron" size={14} style={{ color: MUTED }} />}
      </button>
      {open && children(() => setOpen(false))}
    </div>
  );
}

function TeamsSlotControls({ compact = false }) {
  const f = useFantasy();
  const { t } = useLang();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14, padding: compact ? 0 : 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
        <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.slots.teams")}</span>
        <div className="fz-stepper">
          <button aria-label={t("fz.slots.fewer")} disabled={f.t <= 6} onClick={() => f.set({ t: f.t - 1 })}>−</button>
          <span className="v">{f.t}</span>
          <button aria-label={t("fz.slots.more")} disabled={f.t >= 16} onClick={() => f.set({ t: f.t + 1 })}>+</button>
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.slots.slot")}</span>
        <div className="fz-slots">
          {Array.from({ length: f.t }, (_, i) => i + 1).map((n) => (
            <button key={n} className={n === f.s ? "on" : ""} aria-pressed={n === f.s} onClick={() => f.set({ s: n })}>{n}</button>
          ))}
        </div>
        <span className="fz-meta">{rich(t("fz.slots.snake"), { picks: <span style={{ color: "var(--text-primary)" }}>{f.picks.slice(0, 4).join(", ")}</span> })}</span>
      </div>
    </div>
  );
}

function useSavedLeagues() {
  const { isLoggedIn } = useAuth();
  const [leagues, setLeagues] = useState([]);
  useEffect(() => {
    if (!isLoggedIn) { setLeagues([]); return; }
    fz.drafts.list()
      .then((d) => setLeagues((d.drafts || []).filter((x) => x.kind === "league")))
      .catch(() => setLeagues([]));
  }, [isLoggedIn]);
  return { leagues, isLoggedIn };
}

const K_BY_KEY = Object.fromEntries(FORMATS.map((o) => [o.key, o.k]));

/** Kayıtlı bir kaydın formatı → bağlam yaması (hazır anahtar ya da özel format). */
export function formatPatch(d, league = null) {
  const k = K_BY_KEY[d.format.key];
  return k ? { f: k, custom: null, t: d.teams, s: d.slot || 1, league }
           : { f: "custom", custom: d.format, t: d.teams, s: d.slot || 1, league };
}

/** Kayıtlı ligi seç: hazır formatsa anahtarına, değilse özel formata geç. */
export async function applySavedLeague(f, id) {
  const d = await fz.drafts.get(id);
  f.set(formatPatch(d, { id: d.id, name: d.name }));
}

export function FantasyBar() {
  const f = useFantasy();
  const { t, fmtDate } = useLang();
  const [sheet, setSheet] = useState(false);
  const { leagues, isLoggedIn } = useSavedLeagues();
  const status = seasonStatus(f.meta, t, fmtDate);
  const pickFormat = (k) => f.set({ f: k });
  const { pathname } = useLocation();
  const showProj = f.simAvailable && PROJECTION_PAGES.test(pathname);

  return (
    <>
      <div className="fz-bar">
        <div style={{ flex: 1 }} />
        <Pop label={t("fz.bar.format")} value={f.fmtInfo.label} name={t("fz.bar.change_format")}>
          {(close) => <FormatMenu onPick={(k) => { pickFormat(k); close(); }} onCustom={() => { close(); f.openSettings(); }} />}
        </Pop>
        {showProj && (
          <Pop label={t("fz.projection")} value={projL(t, f.projection)} txt name={t("fz.bar.change_projection")}>
            {(close) => <ProjectionMenu onPick={(k) => { f.setProjection(k); close(); }} />}
          </Pop>
        )}
        <Pop label={t("fz.bar.teams")} value={f.t} chevron={false} name={t("fz.bar.change_size")}>
          {() => <div className="fz-pop" style={{ minWidth: 340 }}><TeamsSlotControls /></div>}
        </Pop>
        <Pop label={t("fz.bar.your_slot")} value={f.s} chevron={false} name={t("fz.bar.change_slot")}>
          {() => <div className="fz-pop" style={{ minWidth: 340 }}><TeamsSlotControls /></div>}
        </Pop>
        <Pop label={t("fz.bar.league")} value={f.league?.name || t("fz.bar.quick")} txt name={t("fz.bar.pick_league")}>
          {(close) => (
            <div className="fz-pop">
              <button className={`fz-pop-item${!f.league ? " on" : ""}`} onClick={() => { f.set({ league: null }); close(); }}>
                <span className="t">{t("fz.bar.quick")}</span><span className="d">{t("fz.bar.quick_d")}</span>
              </button>
              {leagues.map((l) => (
                <button key={l.id} className={`fz-pop-item${f.league?.id === l.id ? " on" : ""}`}
                  onClick={() => { applySavedLeague(f, l.id).catch(() => {}); close(); }}>
                  <span className="t">{l.name}</span>
                  <span className="d">{l.slot
                    ? t("fz.bar.league_d_slot", { label: l.format_label || t("fz.fmt.custom.label"), teams: l.teams, slot: l.slot })
                    : t("fz.bar.league_d", { label: l.format_label || t("fz.fmt.custom.label"), teams: l.teams })}</span>
                </button>
              ))}
              <div className="fz-pop-sep" />
              <div style={{ padding: "6px 12px 8px", fontSize: 13, color: MUTED }}>
                {isLoggedIn ? t("fz.bar.save_hint") : t("fz.bar.signin_hint")}
              </div>
            </div>
          )}
        </Pop>
        <button className="fz-icon-btn" title={t("fz.bar.settings")} aria-label={t("fz.bar.settings")} onClick={f.openSettings}>
          <PaIcon name="sliders" size={18} style={{ color: MUTED }} />
        </button>
        {status && <><span className="fz-bar-sep" /><span className="fz-meta">{status}</span></>}
      </div>

      <div className="fz-bar-phone">
        <span className="status">{status}</span>
        <button className="fz-fmtchip" onClick={() => setSheet(true)} aria-label={t("fz.bar.change_fl")}>
          <span className="f">{f.fmtInfo.short}</span><span className="m">{f.t} · #{f.s}</span>
          <PaIcon name="chevron" size={13} style={{ color: MUTED }} />
        </button>
      </div>

      {sheet && (
        <div className="fz-sheet-root" onClick={() => setSheet(false)}>
          <div className="fz-sheet" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={t("fz.bar.dialog")}>
            <span className="fz-grip" />
            <span className="fz-h3">{t("fz.bar.format")}</span>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {FORMATS.map((o) => (
                <button key={o.k} className={`fz-btn${!f.isCustom && f.f === o.k ? " light" : ""}`} onClick={() => pickFormat(o.k)}>{t(`fz.fmt.${o.k}.label`)}</button>
              ))}
            </div>
            <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{f.fmtInfo.d}</span>
            {showProj && (
              <>
                <span className="fz-h3">{t("fz.projection")}</span>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {PROJECTIONS.map((k) => (
                    <button key={k} className={`fz-btn${f.projection === k ? " light" : ""}`} onClick={() => f.setProjection(k)}>{projL(t, k)}</button>
                  ))}
                </div>
                <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>{projD(t, f.projection)}</span>
              </>
            )}
            <TeamsSlotControls compact />
            <button className="fz-btn" onClick={() => { setSheet(false); f.openSettings(); }}>{t("fz.bar.settings_dots")}</button>
            <button className="fz-btn light" onClick={() => setSheet(false)}>{t("fz.done")}</button>
          </div>
        </div>
      )}
    </>
  );
}
