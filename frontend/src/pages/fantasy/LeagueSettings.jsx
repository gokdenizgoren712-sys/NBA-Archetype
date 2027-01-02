// Lig ayarları (tasarım 2): masaüstünde modal, telefonda tam sayfa sheet.
// Canlı doğrulama backend'in sınırlarıyla aynı (config/fantasy_formats.py LIMITS).
import PaIcon from "../../components/shell/PaIcon";
import { useEffect, useMemo, useState } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { fz } from "./fantasyApi";
import { CATS, useFantasy } from "./useFantasy";

const SLOT_KEYS = ["PG", "SG", "G", "SF", "PF", "F", "C", "Util", "Bench", "IL"];
const SLOT_MAX = { Util: 6, Bench: 6, IL: 5 };
const YAHOO_SLOTS = { PG: 1, SG: 1, G: 1, SF: 1, PF: 1, F: 1, C: 2, Util: 2, Bench: 3, IL: 3 };
const WEIGHT_KEYS = [["PTS", "PTS"], ["REB", "REB"], ["AST", "AST"], ["STL", "STL"], ["BLK", "BLK"], ["TO", "TOV"]];
const YAHOO_WEIGHTS = { PTS: "1", REB: "1.2", AST: "1.5", STL: "3", BLK: "3", TO: "-1" };

function initialFrom(f, defName) {
  if (f.isCustom) {
    const c = f.custom;
    const slots = Object.fromEntries(SLOT_KEYS.map((k) => [k, 0]));
    c.roster.starters.forEach((s) => { slots[s] = (slots[s] || 0) + 1; });
    slots.Bench = c.roster.bench || 0;
    slots.IL = c.roster.il || 0;
    const w = { ...YAHOO_WEIGHTS };
    Object.entries(c.weights || {}).forEach(([k, v]) => { w[k === "TOV" ? "TO" : k] = String(v); });
    return { name: c.label || defName, teams: String(f.t), scoring: c.kind === "points" ? "points" : "cats",
             cats: CATS.map((x) => (c.categories || CATS).includes(x)), w, slots };
  }
  return { name: f.league?.name || defName, teams: String(f.t),
           scoring: f.kind === "points" ? "points" : "cats",
           cats: CATS.map((x) => (f.cats.length ? f.cats : CATS).includes(x)), w: { ...YAHOO_WEIGHTS }, slots: { ...YAHOO_SLOTS } };
}

function toFormat(L, defName) {
  const starters = [];
  SLOT_KEYS.filter((k) => k !== "Bench" && k !== "IL").forEach((k) => { for (let i = 0; i < L.slots[k]; i += 1) starters.push(k); });
  const base = { label: L.name.trim() || defName, matchup: "h2h", teams: parseInt(L.teams, 10),
                 roster: { starters, bench: L.slots.Bench, il: L.slots.IL } };
  if (L.scoring === "cats") return { ...base, kind: "categories", categories: CATS.filter((_, i) => L.cats[i]) };
  return { ...base, kind: "points",
           weights: Object.fromEntries(WEIGHT_KEYS.map(([k, api]) => [api, parseFloat(L.w[k])]).filter(([, v]) => v !== 0 && Number.isFinite(v))) };
}

function Seg({ opts, val, on }) {
  return (
    <div className="fz-seg dark">
      {opts.map(([k, l]) => <button key={k} className={val === k ? "on" : ""} onClick={() => on(k)}>{l}</button>)}
    </div>
  );
}

export default function LeagueSettings() {
  const f = useFantasy();
  const { t, tp } = useLang();
  const { isLoggedIn } = useAuth();
  const [L, setL] = useState(() => initialFrom(f, t("fz.ls.default_name")));
  const [saving, setSaving] = useState(false);
  const [serverErr, setServerErr] = useState("");
  const upd = (o) => setL((s) => ({ ...s, ...o }));

  useEffect(() => {
    const k = (e) => e.key === "Escape" && f.closeSettings();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [f]);

  const tn = parseInt(L.teams, 10);
  const tOk = /^\d+$/.test(String(L.teams).trim()) && tn >= 6 && tn <= 16;
  const nCats = L.cats.filter(Boolean).length;
  const starters = SLOT_KEYS.filter((k) => k !== "Bench" && k !== "IL").reduce((a, k) => a + L.slots[k], 0);
  const badWeight = L.scoring === "points" && WEIGHT_KEYS.some(([k]) => !Number.isFinite(parseFloat(L.w[k])));
  const errs = useMemo(() => {
    const e = [];
    if (!tOk) e.push(t("fz.ls.err.size"));
    if (L.scoring === "cats" && nCats < 3) e.push(t("fz.ls.err.cats"));
    if (starters < 5 || starters > 15) e.push(t("fz.ls.err.starters"));
    if (badWeight) e.push(t("fz.ls.err.weights"));
    return e;
  }, [tOk, L.scoring, nCats, starters, badWeight, t]);
  const drafted = tOk ? tn * (starters + L.slots.Bench) : 0;

  const apply = (league) => {
    f.set({ f: "custom", custom: toFormat(L, t("fz.ls.default_name")), t: tn, league });
    f.closeSettings();
  };

  const save = async () => {
    if (errs.length) return;
    setServerErr("");
    if (!isLoggedIn) { apply(null); return; }
    setSaving(true);
    try {
      const fmt = toFormat(L, t("fz.ls.default_name"));
      const d = await fz.drafts.create({ kind: "league", name: fmt.label, format: fmt, teams: tn,
                                          slot: Math.min(f.s, tn), state: {} });
      apply({ id: d.id, name: d.name });
    } catch (e) {
      setServerErr(e.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fz-overlay" onClick={f.closeSettings}>
      <div className="fz-modal" role="dialog" aria-modal="true" aria-label={t("fz.ls.title")} onClick={(e) => e.stopPropagation()}>
        <div className="fz-modal-head">
          <span className="fz-d" style={{ fontSize: 26 }}>{t("fz.ls.title")}</span>
          <button className="fz-close" aria-label={t("fz.ls.close")} onClick={f.closeSettings}><PaIcon name="close" size={18} /></button>
        </div>
        <div className="fz-modal-body">
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 160px", gap: 16 }}>
            <label className="fz-field"><span>{t("fz.ls.name")}</span>
              <input className="fz-input" value={L.name} maxLength={60} onChange={(e) => upd({ name: e.target.value })} /></label>
            <label className="fz-field"><span>{t("fz.ls.teams")}</span>
              <input className={`fz-input fz-num${tOk ? "" : " bad"}`} style={{ fontSize: 18 }} inputMode="numeric"
                value={L.teams} onChange={(e) => upd({ teams: e.target.value })} aria-invalid={!tOk} />
              {!tOk && <span className="fz-err">{t("fz.ls.size_err")}</span>}
            </label>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <span className="fz-d" style={{ fontSize: 19 }}>{t("fz.ls.scoring")}</span>
              <Seg opts={[["cats", t("fz.ls.cats")], ["points", t("fz.ls.points")]]} val={L.scoring} on={(k) => upd({ scoring: k })} />
            </div>
            {L.scoring === "cats" ? (
              <>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {CATS.map((c, i) => {
                    const on = L.cats[i];
                    return (
                      <button key={c} className="fz-d" aria-pressed={on}
                        style={{ height: 36, padding: "0 13px", border: 0, borderRadius: "var(--radius-frame)", fontSize: 15, cursor: "pointer",
                                 background: on ? "var(--line)" : "transparent", color: on ? "var(--text-primary)" : "var(--text-muted)",
                                 boxShadow: on ? "none" : "inset 0 0 0 1px var(--line)" }}
                        onClick={() => upd({ cats: L.cats.map((x, j) => (j === i ? !x : x)) })}>{c}</button>
                    );
                  })}
                </div>
                <span style={{ fontSize: 13, color: nCats < 3 ? "var(--danger)" : "var(--text-muted)" }}>
                  {nCats < 3 ? t("fz.ls.cats_min") : t(L.cats[8] ? "fz.ls.cats_n_to" : "fz.ls.cats_n_no_to", { n: nCats })}
                </span>
              </>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))", gap: "8px 16px" }}>
                {WEIGHT_KEYS.map(([k]) => (
                  <label key={k} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", height: 44,
                                          padding: "0 4px 0 12px", borderRadius: "var(--radius-frame)", background: "var(--bg-base)" }}>
                    <span className="fz-d" style={{ fontSize: 15, color: "var(--text-muted)" }}>{k}</span>
                    <input className="fz-num" inputMode="decimal" value={L.w[k]}
                      onChange={(e) => upd({ w: { ...L.w, [k]: e.target.value } })}
                      style={{ width: 64, height: 36, border: 0, borderRadius: "var(--radius-frame)", background: "var(--raised)", color: "var(--text-primary)",
                               textAlign: "right", padding: "0 10px", fontSize: 17, outline: "none" }} />
                  </label>
                ))}
              </div>
            )}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
              <span className="fz-d" style={{ fontSize: 19 }}>{t("fz.ls.slots")}</span>
              <span style={{ fontSize: 13, color: "var(--text-muted)" }}>{t("fz.ls.slots_sum", { starters, bench: L.slots.Bench, il: L.slots.IL })}</span>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: "0 28px" }}>
              {SLOT_KEYS.map((k) => (
                <div key={k} className="fz-row" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 48 }}>
                  <span className="fz-d" style={{ fontSize: 16 }}>{k === "Bench" ? t("fz.ls.bench") : k}</span>
                  <div className="fz-stepper" style={{ background: "transparent" }}>
                    <button aria-label={t("fz.ls.fewer", { k: k === "Bench" ? t("fz.ls.bench") : k })} disabled={L.slots[k] <= 0}
                      onClick={() => upd({ slots: { ...L.slots, [k]: Math.max(0, L.slots[k] - 1) } })}>−</button>
                    <span className="v" style={{ width: 28, fontSize: 18 }}>{L.slots[k]}</span>
                    <button aria-label={t("fz.ls.more", { k: k === "Bench" ? t("fz.ls.bench") : k })} disabled={L.slots[k] >= (SLOT_MAX[k] || 4)}
                      onClick={() => upd({ slots: { ...L.slots, [k]: Math.min(SLOT_MAX[k] || 4, L.slots[k] + 1) } })}>+</button>
                  </div>
                </div>
              ))}
            </div>
            {drafted > 220 && (
              <span style={{ fontSize: 13, paddingTop: 6 }}>
                {t("fz.ls.drafted", { teams: tn, spots: starters + L.slots.Bench, n: drafted })}
              </span>
            )}
          </div>
        </div>
        <div className="fz-modal-foot">
          <span className="fz-err" style={{ flex: 1 }}>
            {serverErr || (errs.length ? tp("fz.ls.fix", errs.length, { list: errs.join(" · ") }) : "")}
          </span>
          <button className="fz-btn quiet" onClick={f.closeSettings}>{t("fz.ls.cancel")}</button>
          <button className="fz-gold" disabled={errs.length > 0 || saving} onClick={save}>
            {isLoggedIn ? (saving ? t("fz.ls.saving") : t("fz.ls.save")) : t("fz.ls.use")}
          </button>
        </div>
      </div>
    </div>
  );
}
