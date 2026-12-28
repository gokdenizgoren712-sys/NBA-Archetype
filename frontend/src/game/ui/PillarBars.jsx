import { ERAS, ERA_PILLAR_WEIGHTS } from "../eras";
import { useLang } from "../../contexts/LanguageContext";

// Five Pillars (mockup 3e): era ağırlığına göre CORE / KEY / MINOR etiketli çubuklar,
// altında Weapon ve Gap satırları. fit = computeLineupFit çıktısı (creation, spacing, …).
const PILLARS = ["creation", "spacing", "rim_protection", "perimeter_d", "finishing"];
const pct = (v) => Math.round((v || 0) * 100);
const tone = (v) => (v >= 0.75 ? "var(--sb-good)" : v >= 0.55 ? "var(--sb-warn)" : v >= 0.4 ? "var(--sb-warn-2)" : "var(--sb-bad)");
const weightTag = (w) => (w >= 1.2 ? ["key", "var(--sb-accent)"] : w >= 0.95 ? ["core", "var(--sb-muted)"] : ["minor", "var(--sb-muted)"]);

export default function PillarBars({ fit, simEra }) {
  const { t } = useLang();
  const era = simEra || ERAS[5];
  const W = ERA_PILLAR_WEIGHTS[era.id];
  const scored = PILLARS.map((k) => ({ k, l: t(`gm.vs.pil.${k}`), val: fit[k], w: W[k] }));
  const weapon = [...scored].sort((x, y) => y.w * y.val - x.w * x.val)[0];
  const gap = [...scored].sort((x, y) => y.w * (1 - y.val) - x.w * (1 - x.val))[0];
  return (
    <section className="sb-panel sb-pillars">
      <h2 className="sb-card-title">{t("gm.pb.title")}</h2>
      <div className="rows">
        {scored.map((p) => {
          const [tag, tagColor] = weightTag(p.w);
          return (
            <div key={p.k} className="row" title={t("gm.pb.weight_tip", { era: t(`gm.era.${era.id}.label`), w: p.w.toFixed(2) })}>
              <span className="lb">{p.l} <em style={{ color: tagColor }}>{t(`gm.pb.${tag}`)}</em></span>
              <span className="bar"><i style={{ width: `${pct(p.val)}%`, background: tone(p.val) }} /></span>
              <b style={{ color: tone(p.val) }}>{pct(p.val)}</b>
            </div>
          );
        })}
      </div>
      <p className="line good">{t("gm.pb.weapon", { name: weapon.l, v: pct(weapon.val) })}</p>
      <p className="line bad">{t("gm.pb.gap", { name: gap.l, v: pct(gap.val) })}</p>
    </section>
  );
}
