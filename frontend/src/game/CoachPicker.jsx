import { useState } from "react";
import { gameClass } from "./ui/sportTheme";
import { TrophyIcon } from "./GameIcons";
import { useLang } from "../contexts/LanguageContext";
import "./ui/sport-theme.css";
import "./ui/setup.css";
import "./ui/result.css";

// ── Koç seçimi (mockup 3d / 4d, mobil 12f / 13e) ──────────────────
// Tek oyunculu, Same Screen ve With a Friend paylaşıyor. İki adım: önce kart seçilir,
// sonra CTA ("HIRE STEVE KERR") onaylar — yanlış tıklama sezonu başlatmıyor.

const gradeColor = (g) => (g?.[0] === "A" ? "var(--sb-good)" : g?.[0] === "B" ? "var(--sb-warn)" : g?.[0] === "C" ? "var(--sb-warn-2)" : "var(--sb-bad)");
const initials = (n) => (n || "").split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();
const titleCase = (s) => (s || "").toLowerCase().replace(/(^|[\s-])\w/g, (c) => c.toUpperCase());

function normalize(o, t, tp) {
  const rings = Math.min(o.champs || 0, 6);
  return {
    name: o.name, sub: `${o.years}${o.tag ? ` · ${titleCase(o.tag)}` : ""}`,
    grades: [[t("gm.cp.offense"), o.off], [t("gm.cp.defense"), o.def]],
    foot: rings > 0
      ? <>{Array.from({ length: rings }, (_, i) => <TrophyIcon key={i} size={15} />)}<em>{tp("gm.cp.ring", o.champs)}</em></>
      : <em className="none">{t("gm.cp.no_rings")}</em>,
  };
}

export default function CoachPicker({
  sport = "basketball", title, subtitle, options, onPick, waitingFor = null,
  step, cta,
}) {
  const { t, tp } = useLang();
  const [sel, setSel] = useState(null);
  const last = sel?.name?.split(" ").slice(-1)[0];
  return (
    <section className={gameClass(sport, "sb-coach")}>
      <header className="sb-coach-head">
        <span className="sb-mono step">{step ?? t("gm.cp.step")}</span>
        <h2>{title || t("gm.cp.title")}</h2>
        <p>{subtitle || t("gm.cp.sub")}</p>
      </header>

      {waitingFor ? (
        <p className="sb-coach-wait">{t("gm.cp.wait", { name: waitingFor })}</p>
      ) : (
        <>
          <div className="sb-coach-grid">
            {options.map((o) => {
              const v = normalize(o, t, tp);
              const on = sel?.name === o.name;
              return (
                <article key={o.name} className={`sb-ccard${on ? " on" : ""}`}>
                  <span className="ini">{initials(o.name)}</span>
                  <h3>{o.name}</h3>
                  <span className="sub">{v.sub}</span>
                  <span className="grades">
                    {v.grades.map(([label, g]) => (
                      <span key={label}><b style={{ color: gradeColor(g) }}>{g}</b><i>{label}</i></span>
                    ))}
                  </span>
                  <span className="foot">{v.foot}</span>
                  <button type="button" className={`sb-btn${on ? " solid" : ""}`} aria-pressed={on} onClick={() => setSel(o)}>
                    {on ? t("gm.cp.selected") : t("gm.cp.choose")}
                  </button>
                </article>
              );
            })}
          </div>
          <div className="sb-coach-actions">
            <button type="button" className="sb-btn solid cta md" disabled={!sel} onClick={() => sel && onPick(sel)}>
              {sel ? (cta ? cta(last, sel.name) : t("gm.cp.hire", { name: sel.name })) : t("gm.cp.pick")}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
