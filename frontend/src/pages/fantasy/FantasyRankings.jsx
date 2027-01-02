// Tasarım 3 — Sıralamalar: formata göre değer, kademeler, punt, G/Z.
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import PaIcon from "../../components/shell/PaIcon";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import {
  BAD, ErrorNote, FLAGS, flagL, GOOD, InfoTip, MiniCat, PlayerMeta, ProjectionTag, RangeBar, SkeletonList, TierHeader, fmt1, sgn,
} from "./ui";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich.jsx";
import { FORMATS, useAsync, useFantasy, useIsPhone } from "./useFantasy";

const HEAD_LABELS = new Set(["Player", "Games", "Value range", "ADP", "vs ADP", "FP / game", "Season", "Over repl.", "Season range", "Weekly best", "Per game", "Volatility", "4-game wks", "G-score", "Z-score"]);
const PAGE = 40;
const POS = ["All", "PG", "SG", "SF", "PF", "C"];

function diffCell(d) {
  if (d == null) return { t: "–", c: "var(--text-muted)" };
  const r = Math.round(d);
  return { t: `${r > 0 ? "+" : r < 0 ? "−" : "±"}${Math.abs(r)}`, c: r >= 3 ? GOOD : r <= -3 ? BAD : "var(--text-muted)" };
}

// Tavan endeksi = 4 maçın en iyisi / ortalama. Eşikler draftlanabilir ilk 156
// oyuncunun üçte birlik dilimleri (2026-09-29: 1.30 ve 1.385).
function volatility(ci, t) {
  if (ci == null) return { t: "–", c: "var(--text-primary)" };
  const l = ci < 1.3 ? "Low" : ci < 1.385 ? "Mid" : "High";
  return { t: `${t(`fz.rk.vol.${l}`)} ${ci.toFixed(2)}×`, c: l === "High" ? GOOD : "var(--text-primary)" };
}

// Sıralama yönü: aşağı ok; artan sırada yukarı döner.
const Dir = ({ asc, size = 12 }) => <PaIcon name="chevron" size={size} style={{ display: "inline-block", verticalAlign: "-0.125em", transform: asc ? "rotate(180deg)" : undefined }} />;

// Sıralama durumu: null = varsayılan (değere göre, en iyi önce). Sütun tıklaması: varsayılan yön → ters yön → sıfırla.
const DEFAULT_DIR = (key) => (key === "adp" ? "asc" : "desc");
function nextSort(cur, key) {
  if (key === "value") return cur ? (cur.key === "value" && cur.dir === "desc" ? { key, dir: "asc" } : null) : { key, dir: "asc" };
  const def = DEFAULT_DIR(key);
  if (!cur || cur.key !== key) return { key, dir: def };
  return cur.dir === def ? { key, dir: def === "asc" ? "desc" : "asc" } : null;
}

function Dropdown({ label, value, options, onPick }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const h = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [open]);
  const cur = options.find((o) => o.k === value);
  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button className={`fz-chipbtn${value ? " on" : ""}`} aria-haspopup="true" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {cur ? cur.l : label}<PaIcon name="chevron" size={13} style={{ color: "var(--text-muted)" }} />
      </button>
      {open && (
        <div className="fz-pop" style={{ left: 0, right: "auto", minWidth: 220 }}>
          <button className={`fz-pop-item${!value ? " on" : ""}`} style={{ minHeight: 40 }} onClick={() => { onPick(null); setOpen(false); }}>
            <span style={{ fontSize: 14 }}>{t("fz.rk.any", { label: label.toLowerCase() })}</span>
          </button>
          {options.map((o) => (
            <button key={o.k} className={`fz-pop-item${value === o.k ? " on" : ""}`} style={{ minHeight: 40, flexDirection: "row", alignItems: "center", justifyContent: "flex-start", gap: 8 }}
              onClick={() => { onPick(o.k); setOpen(false); }}>
              {o.dot && <i style={{ width: 6, height: 6, borderRadius: 3, background: o.dot }} />}
              <span style={{ fontSize: 14 }}>{o.l}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function FantasyRankings() {
  const f = useFantasy();
  const { t, fmtNumber, fmtDate, lang } = useLang();
  const hd = (l) => (HEAD_LABELS.has(l) ? t(`fz.rk.h.${l.replace(/\W+/g, "_").replace(/_$/, "")}`) : l);
  const navigate = useNavigate();
  const phone = useIsPhone();
  const [punt, setPunt] = useState([]);
  const [metric, setMetric] = useState("g");
  const [pos, setPos] = useState("All");
  const [q, setQ] = useState("");
  const [qDeb, setQDeb] = useState("");
  const [arch, setArch] = useState(null);
  const [flag, setFlag] = useState(null);
  const [limit, setLimit] = useState(PAGE);
  const [sort, setSort] = useState(null);
  const [disagreeRaw, setDisagree] = useState(false);     // yalnız model ile simülasyonun ayrıştığı oyuncular (|ΔFP| ≥ 2)
  const simOk = f.simAvailable;
  const disagree = disagreeRaw && simOk;                  // simülasyon kapanırsa liste de kapanır
  const src = f.projection;                               // genel Projeksiyon seçicisi (FantasyBar)

  useEffect(() => { const t = setTimeout(() => setQDeb(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  // Format değişince kategori bağımlı seçimler sıfırlanır
  useEffect(() => { setPunt([]); setMetric(f.isH2H ? "g" : "z"); setLimit(PAGE); setSort(null); }, [f.f, f.custom, f.isH2H]);
  const pickSort = (next) => { setSort(next); setLimit(PAGE); };

  const isCats = f.kind === "categories";
  const m = isCats ? metric : undefined;
  // Yalnız bu formatta geçerli punt'lar gider: format değişince sıfırlama efekti
  // bir çizim geç kalıyor ve ilk istek eski punt'la (ör. Points'e FT%) 422 alıyordu.
  const effPunt = isCats ? punt.filter((c) => f.cats.includes(c)) : [];
  const key = JSON.stringify([f.apiFormat, f.apiTeams, effPunt, m, pos, qDeb, arch, flag, limit, sort, src, disagree]);
  const { data, error, loading, reload } = useAsync(() => fz.rankings(f.apiFormat, f.apiTeams, {
    punt: effPunt, metric: m, position: pos === "All" ? null : pos, search: qDeb || null, archetype: arch, flag, limit,
    sort: sort?.key ?? (disagree ? "sim_gap" : undefined), dir: sort?.dir, source: src, disagree,
  }), key);

  // Format değişirken eski formatın satırları yeni başlıklarla çizilmesin.
  const fresh = data && data.format?.key === (f.isCustom ? "custom" : f.fmtInfo.key);
  const players = fresh ? data.players : [];
  const valKey = isCats ? (metric === "z" ? "value_z" : "value_g") : null;
  const valOf = (p) => (isCats ? p[valKey] : f.kind === "points" ? p.fp_game : p.hs_week_avg);
  const rangeOf = (p) => (isCats ? p[`${valKey}_range`] : f.kind === "points" ? p.fp_total_range : null);
  const rangeVal = (p) => (isCats ? p[valKey] : p.fp_total);
  const ranges = players.map(rangeOf).filter(Boolean);
  const rMin = ranges.length ? Math.min(...ranges.map((r) => r[0])) : 0;
  const rMax = ranges.length ? Math.max(...ranges.map((r) => r[1])) : 1;

  // Kademelere böl; "drop-off" = önceki kademenin son değeri − bu kademenin ilk değeri
  const tiers = [];
  players.forEach((p, i) => {
    const last = tiers[tiers.length - 1];
    if (!last || last.n !== p.tier) {
      const prev = players[i - 1];
      tiers.push({ n: p.tier, drop: prev ? t("fz.rk.drop", { n: fmt1(Math.abs(valOf(prev) - valOf(p)), 1) }) : "", rows: [] });
    }
    tiers[tiers.length - 1].rows.push(p);
  });

  const np = punt.length;
  const togglePunt = (c) => setPunt((cur) => (cur.includes(c) ? cur.filter((x) => x !== c) : cur.length >= 3 ? cur : [...cur, c]));
  const clear = () => { setPos("All"); setQ(""); setArch(null); setFlag(null); setDisagree(false); };

  const sub = isCats
    ? t(metric === "g" ? "fz.rk.sub.g" : f.isH2H ? "fz.rk.sub.z" : "fz.rk.sub.z_roto", { t: f.t, fmt: f.fmtInfo.label })
    : f.kind === "points" ? t("fz.rk.sub.points", { t: f.t, fmt: f.fmtInfo.label })
      : t("fz.rk.sub.hs", { t: f.t });

  const cats = f.cats;
  const cols = isCats
    ? `36px minmax(0,1fr) 78px repeat(${cats.length},46px) 52px 88px 58px 74px`
    : "36px minmax(0,1fr) 90px 70px 80px 90px 140px 58px 74px";
  // [etiket, hizalama, soluk mu, sıralama anahtarı]. Oyuncu ve değer aralığı sıralanmaz.
  const valueHead = metric === "g" ? "G-score" : "Z-score";
  const heads = isCats
    ? [["#", "center", false, "value"], ["Player", "left"], [valueHead, "right", false, "value"],
       ...cats.map((c) => [c, "center", punt.includes(c), `cat:${c}`]), ["Games", "center", false, "games"], ["Value range", "left"],
       ["ADP", "right", false, "adp"], ["vs ADP", "right", false, "adp_diff"]]
    : f.kind === "points"
      ? [["#", "center", false, "value"], ["Player", "left"], ["FP / game", "right", false, "fp_game"], ["Games", "right", false, "games"],
         ["Season", "right", false, "fp_total"], ["Over repl.", "right", false, "over_repl"],
         ["Season range", "left"], ["ADP", "right", false, "adp"], ["vs ADP", "right", false, "adp_diff"]]
      : [["#", "center", false, "value"], ["Player", "left"], ["Weekly best", "right", false, "value"], ["Per game", "right", false, "fp_game"],
         ["Volatility", "right", false, "ceiling"], ["4-game wks", "right", false, "four"], ["Games", "right", false, "games"],
         ["ADP", "right", false, "adp"], ["vs ADP", "right", false, "adp_diff"]];
  const sortLabel = (k) => hd((heads.find((h) => h[3] === k && h[0] !== "#") || heads.find((h) => h[3] === k) || [k])[0]);
  const flat = !!sort || disagree;                      // sıralı görünümde ve ayrışanlar listesinde kademeler anlamsız
  const HEAD_TIPS = {
    "vs ADP": t("fz.rk.tip.vs_adp"),
    ADP: t("fz.rk.tip.adp"),
    Games: t("fz.rk.tip.games"),
  };

  const archOpts = Object.keys(ARCHETYPE_COLOR).map((k) => ({ k, l: k, dot: ARCHETYPE_COLOR[k] }));
  const flagOpts = Object.keys(FLAGS).map((k) => ({ k, l: flagL(t, k) }));
  const openPlayer = (p) => navigate(`/basketball/fantasy/player/${p.player_id}`);

  // Satırlar bileşen değil düz render fonksiyonu: sayfa içinde tanımlı bileşen
  // her çizimde yeni tip olur ve 300 satırın hepsi yeniden bağlanırdı.
  const deskRow = (p) => {
    const d = diffCell(p.adp_diff);
    return (
      <div key={p.player_id} className="fz-tr" style={{ gridTemplateColumns: cols }} onClick={() => openPlayer(p)} role="link" tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && openPlayer(p)}>
        <span className="fz-num fz-muted" style={{ fontSize: 16, textAlign: "center" }}>{p.rank}</span>
        <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
          <span className="fz-pname">{p.name}</span><PlayerMeta p={p} gap={disagree} />
        </div>
        {isCats ? (
          <>
            <span className="fz-num" style={{ fontSize: 19, textAlign: "right" }}>{fmt1(valOf(p))}</span>
            {cats.map((c) => <MiniCat key={c} z={p.categories?.[c]?.[metric]} dim={punt.includes(c)} />)}
            <span className="fz-num" style={{ fontSize: 15, fontWeight: 600, textAlign: "center" }}>{Math.round(p.proj_gp)}</span>
            <RangeBar lo={rangeOf(p)?.[0]} hi={rangeOf(p)?.[1]} v={rangeVal(p)} min={rMin} max={rMax}
              title={rangeOf(p) ? t("fz.rk.to_text", { lo: fmt1(rangeOf(p)[0]), hi: fmt1(rangeOf(p)[1]) }) : undefined} />
          </>
        ) : f.kind === "points" ? (
          <>
            <span className="fz-num" style={{ fontSize: 19, textAlign: "right" }}>{fmt1(p.fp_game)}</span>
            <span className="fz-num" style={{ fontSize: 15, fontWeight: 600, textAlign: "right" }}>{Math.round(p.proj_gp)}</span>
            <span className="fz-num" style={{ fontSize: 15, fontWeight: 600, textAlign: "right" }}>{fmtNumber(Math.round(p.fp_total))}</span>
            <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: p.value_over_replacement >= 0 ? GOOD : BAD }}>
              {sgn(p.value_over_replacement, 0)}</span>
            <RangeBar lo={p.fp_total_range?.[0]} hi={p.fp_total_range?.[1]} v={p.fp_total} min={rMin} max={rMax}
              title={p.fp_total_range ? `${p.fp_total_range[0]}–${p.fp_total_range[1]}` : undefined} />
          </>
        ) : (
          <>
            <span className="fz-num" style={{ fontSize: 19, textAlign: "right" }}>{fmt1(p.hs_week_avg)}</span>
            <span className="fz-num" style={{ fontSize: 15, fontWeight: 600, textAlign: "right" }}>{fmt1(p.fp_game)}</span>
            <span style={{ fontSize: 13, textAlign: "right", color: volatility(p.ceiling_index, t).c }}>{volatility(p.ceiling_index, t).t}</span>
            <span className="fz-num" style={{ fontSize: 15, fontWeight: 600, textAlign: "right" }}>{p.four_game_weeks}</span>
            <span className="fz-num" style={{ fontSize: 15, fontWeight: 600, textAlign: "right" }}>{Math.round(p.proj_gp)}</span>
          </>
        )}
        <span className="fz-num fz-muted" style={{ fontSize: 15, fontWeight: 600, textAlign: "right" }}>{Math.round(p.adp)}</span>
        <span className="fz-num" style={{ fontSize: 15, textAlign: "right", color: d.c }}>{d.t}</span>
      </div>
    );
  };

  // "Where the model and the simulation disagree": iki sayı yan yana, işaretli fark. Hepsi oyuncu başına fantezi puanı (G/Z değil).
  const gapTone = (d) => (d > 0 ? GOOD : d < 0 ? BAD : "var(--text-muted)");
  const differRow = (p) => (
    <div key={p.player_id} className="fz-differ" role="link" tabIndex={0} onClick={() => openPlayer(p)}
      onKeyDown={(e) => e.key === "Enter" && openPlayer(p)}
      style={{ gridTemplateColumns: phone ? undefined : "36px minmax(0,1fr) 230px 90px" }}>
      {!phone && <span className="fz-num fz-muted" style={{ fontSize: 16, textAlign: "center" }}>{p.rank}</span>}
      <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
        <span className="fz-pname">{p.name}</span><PlayerMeta p={p} />
      </div>
      <span className="pair"><span>{t("fz.rk.model")}<b>{fmt1(p.fp_model)}</b></span><span>{t("fz.rk.simulation")}<b>{fmt1(p.fp_sim)}</b></span></span>
      <span className="gap" style={{ color: gapTone(p.sim_delta) }}>{sgn(p.sim_delta)}</span>
    </div>
  );

  const phoneRow = (p) => {
    const d = diffCell(p.adp_diff);
    return (
      <div key={p.player_id} className="fz-row" style={{ display: "flex", flexDirection: "column", gap: 10, padding: "12px 0", cursor: "pointer" }} onClick={() => openPlayer(p)}>
        <div style={{ display: "grid", gridTemplateColumns: "28px minmax(0,1fr) auto", gap: 10, alignItems: "center" }}>
          <span className="fz-num fz-muted" style={{ fontSize: 16 }}>{p.rank}</span>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
            <span className="fz-pname" style={{ fontSize: 15 }}>{p.name}</span><PlayerMeta p={p} gap={disagree} />
          </div>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
            <span className="fz-num" style={{ fontSize: 20, lineHeight: 1 }}>{fmt1(valOf(p))}</span>
            <span style={{ fontSize: 12, color: d.c }}>ADP {Math.round(p.adp)} · {d.t}</span>
          </div>
        </div>
        {isCats && (
          <div style={{ display: "grid", gridTemplateColumns: `repeat(${cats.length},1fr)`, gap: 2, paddingLeft: 38 }}>
            {cats.map((c) => {
              const z = p.categories?.[c]?.[metric];
              const w = Math.min(Math.abs(z || 0) / 3, 1) * 50;
              return (
                <div key={c} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4, opacity: punt.includes(c) ? 0.35 : 1 }}>
                  <span className="fz-meta">{c}</span>
                  <div style={{ position: "relative", width: 24, height: 4, borderRadius: 2, background: "var(--field)" }}>
                    <span style={{ position: "absolute", top: 0, height: 4, borderRadius: 2, left: `${z >= 0 ? 50 : 50 - w}%`, width: `${w}%`, background: z >= 0 ? GOOD : BAD }} />
                  </div>
                </div>
              );
            })}
          </div>
        )}
        {f.kind === "points" && (
          <div style={{ display: "flex", gap: 18, paddingLeft: 38, fontSize: 12, color: "var(--text-muted)" }}>
            <span>{t("fz.rk.games_s")} <span style={{ color: "var(--text-primary)" }}>{Math.round(p.proj_gp)}</span></span>
            <span>{t("fz.rk.season_s")} <span style={{ color: "var(--text-primary)" }}>{fmtNumber(Math.round(p.fp_total))}</span></span>
            <span>{t("fz.rk.over_s")} <span style={{ color: p.value_over_replacement >= 0 ? GOOD : BAD }}>{sgn(p.value_over_replacement, 0)}</span></span>
          </div>
        )}
        {f.kind === "high_score" && (
          <div style={{ display: "flex", gap: 18, paddingLeft: 38, fontSize: 12, color: "var(--text-muted)" }}>
            <span>{t("fz.rk.per_game_s")} <span style={{ color: "var(--text-primary)" }}>{fmt1(p.fp_game)}</span></span>
            <span>{t("fz.rk.vol_s")} <span style={{ color: volatility(p.ceiling_index, t).c }}>{volatility(p.ceiling_index, t).t}</span></span>
            <span>{t("fz.rk.four_s")} <span style={{ color: "var(--text-primary)" }}>{p.four_game_weeks}</span></span>
          </div>
        )}
      </div>
    );
  };

  const valueTip = (
    <>
      <p><b>{t("fz.rk.vtip.z_name")}</b>: {t("fz.rk.vtip.z_body")}</p>
      <p><b>{t("fz.rk.vtip.g_name")}</b>: {t("fz.rk.vtip.g_body")}</p>
    </>
  );
  const sortable = heads.filter((h) => h[3] && h[3] !== "value" || h[0] === valueHead || h[0] === "Weekly best" || h[0] === "Over repl.");
  const filterRow = (
    <>
      <span className="fz-desk-only" style={{ width: 1, height: 22, background: "var(--line)" }} />
      <Dropdown label={t("fz.rk.archetype")} value={arch} options={archOpts} onPick={setArch} />
      <button className={`fz-chipbtn${flag === "rookie" ? " on" : ""}`} onClick={() => setFlag(flag === "rookie" ? null : "rookie")}>{t("fz.rk.rookies")}</button>
      <Dropdown label={t("fz.rk.flags")} value={flag === "rookie" ? null : flag} options={flagOpts.filter((o) => o.k !== "rookie")} onPick={setFlag} />
      <div style={{ flex: 1 }} />
      {sort && (
        <button className="fz-chipbtn on" onClick={() => pickSort(null)} title={t("fz.rk.reset_title")}>
          {rich(t("fz.rk.sorted_by", { l: sortLabel(sort.key) }), { dir: <Dir asc={sort.dir === "asc"} /> })}
        </button>
      )}
      {phone && (
        <label className="fz-meta" style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {t("fz.rk.sort")}
          <select className="fz-btn sm" value={sort?.key || ""} aria-label={t("fz.rk.sort_players")}
            onChange={(e) => pickSort(e.target.value ? { key: e.target.value, dir: DEFAULT_DIR(e.target.value) } : null)}>
            <option value="">{t("fz.rk.default")}</option>
            {[...new Map(sortable.filter((h) => h[3] !== "value").map((h) => [h[3], h])).values()].map((h) => <option key={h[3]} value={h[3]}>{hd(h[0])}</option>)}
          </select>
          {sort && <button className="fz-chipbtn" onClick={() => pickSort({ key: sort.key, dir: sort.dir === "asc" ? "desc" : "asc" })} aria-label={t("fz.rk.reverse")}><Dir asc={sort.dir === "asc"} size={16} /></button>}
        </label>
      )}
      {simOk && (
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <div className="fz-seg sm" role="group" aria-label={t("fz.rk.which_show")}>
            <button aria-pressed={!disagree} className={!disagree ? "on" : ""} onClick={() => { setDisagree(false); setLimit(PAGE); }}>{t("fz.rk.all_players")}</button>
            <button aria-pressed={disagree} className={disagree ? "on" : ""} onClick={() => { setDisagree(true); setSort(null); setLimit(PAGE); }}>{t("fz.rk.differ")}</button>
          </div>
          <InfoTip label={t("fz.rk.disagree_label")} title={t("fz.rk.disagree_short")}>
            <p>{rich(t("fz.rk.disagree_p1"), { n: <b>{t("fz.rk.n_or_more", { n: f.meta?.disagree_fp ?? 2 })}</b> })}</p>
            <p>{t("fz.rk.disagree_p2")}</p>
          </InfoTip>
        </div>
      )}
      {isCats && f.isH2H && (
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="fz-meta">{t("fz.rk.value")}</span>
          <div className="fz-seg sm">
            {[["g", t("fz.rk.h.G_score")], ["z", t("fz.rk.h.Z_score")]].map(([k, l]) => (
              <button key={k} className={metric === k ? "on" : ""} onClick={() => setMetric(k)}>{l}</button>
            ))}
          </div>
          <InfoTip label={t("fz.rk.gz_label")} title={t("fz.rk.gz_title")}>{valueTip}</InfoTip>
        </div>
      )}
    </>
  );
  const puntRow = isCats && (
    <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
      <span className="fz-sub" style={{ fontSize: 13, width: 40 }}>{t("fz.rk.punt")}</span>
      {cats.map((c) => {
        const off = punt.includes(c);
        return (
          <button key={c} className={`fz-punt${off ? " off" : ""}`} aria-pressed={off}
            disabled={!off && np >= 3} onClick={() => togglePunt(c)}>{c}</button>
        );
      })}
      <span className="fz-meta" style={{ marginLeft: 8 }}>
        {np >= 3 ? t("fz.rk.punt_max") : np ? t("fz.rk.punt_n", { n: np }) : t("fz.rk.punt_hint")}
      </span>
    </div>
  );

  return (
    <>
      <SEO title={t("fz.rk.seo_title")} description={t("fz.rk.seo_desc")} path="/basketball/fantasy/rankings" />
      <div className="fz-page" style={{ gap: 18 }}>
        <div className="fz-head">
          <div className="fz-head-l"><p className="pa-eyebrow">{t("fz.rk.eyebrow")}</p><h1 className="fz-h1">{t("fz.rk.h1")}</h1><span className="fz-sub">{sub}</span><ProjectionTag />{f.meta?.inseason_as_of && <span className="fz-meta">{t("fz.rk.updated", { date: fmtDate(new Date(`${f.meta.inseason_as_of}T00:00:00`), { month: "short", day: "numeric" }) })}</span>}</div>
          <div className={`fz-seg${phone ? " scroll" : ""}`}>
            {FORMATS.map((o) => (
              <button key={o.k} className={!f.isCustom && f.f === o.k ? "on" : ""} onClick={() => f.set({ f: o.k })}>{t(`fz.fmt.${o.k}.short`)}</button>
            ))}
            {f.isCustom && <button className="on">{f.fmtInfo.label}</button>}
          </div>
        </div>

        <div className="fz-sticky">
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: phone ? "nowrap" : "wrap", overflowX: phone ? "auto" : "visible" }}>
            <label className={`fz-search${q ? " filled" : ""}`} style={phone ? { minWidth: 150 } : undefined}>
              <PaIcon name="search" size={16} style={{ color: "var(--text-muted)" }} />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("fz.rk.search")} aria-label={t("fz.rk.search")} />
            </label>
            <div style={{ display: "flex", gap: 2, flexWrap: phone ? "nowrap" : "wrap" }}>
              {POS.map((k) => <button key={k} className={`fz-chipbtn${pos === k ? " on" : ""}`} onClick={() => setPos(k)}>{k}</button>)}
            </div>
            {!phone && filterRow}
          </div>
          {!phone && puntRow}
          {!phone && !disagree && (
            <div className="fz-thead" style={{ gridTemplateColumns: cols }}>
              {heads.map(([l, a, dim, k]) => {
                const active = k && (k === "value" ? !sort || sort.key === "value" : sort?.key === k);
                const dir = k === "value" ? (sort?.key === "value" ? sort.dir : "desc") : sort?.dir;
                const tip = HEAD_TIPS[l]; const hl = hd(l);
                return (
                  <span key={l} style={{ textAlign: a, opacity: dim ? 0.35 : 1, display: "flex", alignItems: "center", gap: 4,
                    justifyContent: a === "right" ? "flex-end" : a === "center" ? "center" : "flex-start" }}>
                    {k ? (
                      <button className={`fz-sort ${a[0]}${active && (sort || k !== "value" || l !== "#") ? " on" : ""}`} onClick={() => pickSort(nextSort(sort, k))}
                        aria-label={t("fz.rk.sort_by", { l: hl })} style={{ width: "auto" }}
                        title={l === valueHead || l === "Weekly best" || l === "Over repl." ? t("fz.rk.sort_value") : t("fz.rk.sort_by", { l: hl })}>
                        {hl}<span className="ar" aria-hidden="true"><Dir asc={active && dir === "asc"} /></span>
                      </button>
                    ) : hl}
                    {tip && <InfoTip label={t("fz.rk.what_is", { l: hl })} align={a === "right" ? "right" : "left"}><p>{tip}</p></InfoTip>}
                    {isCats && f.isH2H && l === valueHead && (
                      <InfoTip label={t("fz.rk.gz_label")} title={t("fz.rk.explained", { l: hd(valueHead) })}>{valueTip}</InfoTip>
                    )}
                  </span>
                );
              })}
            </div>
          )}
        </div>
        {phone && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>{filterRow}</div>
            {puntRow}
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column" }}>
          {error && !data && <ErrorNote error={error} onRetry={reload} />}
          {loading && !fresh && <SkeletonList rows={10} />}
          {disagree && (
            <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: "4px 0 12px" }}>
              <h2 className="fz-h2">{t("fz.rk.disagree_h2")}</h2>
              <p className="fz-differintro">{t("fz.rk.disagree_intro", { n: f.meta?.disagree_fp ?? 2 })}</p>
              <div className="fz-seg sm" role="group" aria-label={t("fz.rk.order")} style={{ alignSelf: "flex-start" }}>
                {[[t("fz.rk.o.gap"), null], [t("fz.rk.o.sim"), { key: "sim_delta", dir: "desc" }], [t("fz.rk.o.model"), { key: "sim_delta", dir: "asc" }]].map(([l, v]) => (
                  <button key={l} className={(sort?.key ?? null) === (v?.key ?? null) && (sort?.dir ?? null) === (v?.dir ?? null) ? "on" : ""} onClick={() => pickSort(v)}>{l}</button>
                ))}
              </div>
            </div>
          )}
          {!phone && disagree && (
            <div className="fz-diffhead" style={{ gridTemplateColumns: "36px minmax(0,1fr) 230px 90px" }}>
              <span style={{ textAlign: "center" }}>#</span><span>{hd("Player")}</span><span>{t("fz.rk.fp_per_game")}</span><span style={{ textAlign: "right" }}>{t("fz.rk.gap")}</span>
            </div>
          )}
          <div style={{ opacity: loading && data ? 0.55 : 1, transition: "opacity .15s" }}>
            {disagree
              ? players.map(differRow)
              : flat
              ? players.map((p) => (phone ? phoneRow(p) : deskRow(p)))
              : tiers.map((tr) => (
                <div key={`${tr.n}-${tr.rows[0].player_id}`}>
                  <TierHeader label={t("fz.rk.tier", { n: tr.n })} drop={phone ? "" : tr.drop} />
                  {tr.rows.map((p) => (phone ? phoneRow(p) : deskRow(p)))}
                </div>
              ))}
          </div>
          {fresh && !loading && players.length === 0 && (
            <div className="fz-state">
              <span className="t">{disagree ? t("fz.rk.none_differ", { n: f.meta?.disagree_fp ?? 2 }) : t("fz.rk.none")}</span>
              <span className="b">{[pos !== "All" && pos, flag && FLAGS[flag] && flagL(t, flag), arch, qDeb && `“${qDeb}”`].filter(Boolean).join(" · ")}</span>
              <button className="fz-btn sm" style={{ marginTop: 6 }} onClick={clear}>{t("fz.rk.clear")}</button>
            </div>
          )}
          {fresh && (
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: 18, gap: 12, flexWrap: "wrap" }}>
              <span className="fz-meta">
                {t("fz.rk.showing", { n: players.length, m: data.matched })}
                {isCats || f.kind === "points" ? t("fz.rk.range_note") : ""}
              </span>
              {players.length < data.matched && (
                <button className="fz-btn" onClick={() => setLimit((l) => Math.min(l + PAGE, 300))} disabled={limit >= 300}>
                  {limit >= 300 ? t("fz.rk.top300") : t("fz.rk.load_more", { n: PAGE })}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
