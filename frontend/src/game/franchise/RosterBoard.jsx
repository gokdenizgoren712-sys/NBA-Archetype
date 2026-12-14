import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import useMediaQuery from "../../hooks/useMediaQuery";
import GameCard from "../duel/GameCard";
import BondLayer from "../duel/BondLayer";
import { initialBoard, boardReducer, boardCheck, STARTERS, ROSTER } from "./franchiseModel";

/** Kadro tahtası: 5 starter + 3 yedek (+ fazla/bırakılan kartlar tepsisi). Masaüstü sürükle-bırak, mobil dokun-seç — aynı reducer.
 *  Maaş çubuğu (tavan API'den), anlık güç önizlemesi (sunucu), pair_fit bağları (≤3). */
export default function RosterBoard({ view, onConfirm, onStrength, busy, error }) {
  const { t } = useLang();
  const mobile = useMediaQuery("(max-width: 640px)");
  const [st, dispatch] = useReducer(boardReducer, view, initialBoard);
  const cards = view.roster;
  const byId = useMemo(() => Object.fromEntries(cards.map((c) => [c.id, c])), [cards]);
  const chk = boardCheck(st, cards, view.cap);
  const starters = chk.kept.slice(0, STARTERS);
  const bench = chk.kept.slice(STARTERS, ROSTER);
  const extra = chk.kept.slice(ROSTER);
  const key = starters.join("|");
  const [prev, setPrev] = useState({ key: "", v: null });
  useEffect(() => {
    if (starters.length !== STARTERS) return undefined;
    let live = true;
    onStrength(starters).then((r) => { if (live) setPrev({ key, v: r }); }).catch(() => {});
    return () => { live = false; };
  }, [key]);   // eslint-disable-line react-hooks/exhaustive-deps
  const strength = starters.length === STARTERS && prev.key === key ? prev.v : null;
  const rowRef = useRef(null);
  const tap = (id) => dispatch({ type: "tap", id });
  const dnd = (id) => ({
    draggable: !mobile, onDragStart: (e) => { e.dataTransfer.setData("text/plain", id); e.dataTransfer.effectAllowed = "move"; },
    onDragOver: (e) => e.preventDefault(), onDrop: (e) => { e.preventDefault(); dispatch({ type: "swap", a: e.dataTransfer.getData("text/plain"), b: id }); },
  });
  const cell = (id, size, cls) => (
    <div key={id} className={`fr-cell ${cls}`}>
      <GameCard card={byId[id]} size={size} selected={st.sel === id} onClick={() => tap(id)} {...dnd(id)} />
    </div>
  );
  const selReleased = st.sel != null && st.released.includes(st.sel);
  const need = chk.kept.length - ROSTER;
  const msg = chk.problems.includes("too_many") ? `${t("fr_release_n")} ${need}` : chk.problems.includes("too_few") ? t("fr_too_few") : chk.problems.includes("over_cap") ? t("fr_over_cap") : "";

  return (
    <section className="fr-board" aria-label={t("fr_roster_title")}>
      <div className="fr-board-main">
        <p className="ax-eyebrow">{t("fr_starters")}</p>
        <div className="fr-row starters" ref={rowRef}>
          <BondLayer rowRef={rowRef} pairs={strength?.pair_fit || []} lineupIds={starters} byId={byId} t={t} />
          {starters.map((id) => cell(id, mobile ? "sm" : "xs", "starter"))}
        </div>
        <p className="ax-eyebrow">{t("fr_bench")}</p>
        <div className="fr-row bench">{bench.map((id) => cell(id, "xs", "bench"))}</div>
        {(extra.length > 0 || st.released.length > 0) && (
          <>
            <p className="ax-eyebrow">{t("fr_release_tray")}</p>
            <div className="fr-row tray">
              {extra.map((id) => cell(id, "xs", "extra"))}
              {st.released.map((id) => <div key={id} className="fr-cell released"><GameCard card={byId[id]} size="xs" disabled selected={st.sel === id} onClick={() => tap(id)} tag={t("fr_released")} /></div>)}
            </div>
          </>
        )}
        <p className="ax-note">{mobile ? t("fr_tap_hint") : t("fr_drag_hint")}</p>
      </div>

      <aside className="fr-side" aria-label={t("fr_summary")}>
        <div className={`duel-salary${chk.spent > view.cap ? " over" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={view.cap} aria-valuenow={chk.spent} aria-label={t("duel_salary")}>
          <div className="duel-salary-fill" style={{ width: `${chk.pct}%` }} />
          <span>{t("duel_salary")}: ${chk.spent} / ${view.cap} · {t("duel_left")} ${chk.left}</span>
        </div>
        {strength?.strength ? (
          <div className="fr-strength" aria-live="polite">
            <p className="ax-eyebrow">{t("fr_lineup_strength")}</p>
            <dl>
              <div><dt>{t("duel_fit")}</dt><dd>×{strength.strength.mult.toFixed(2)}</dd></div>
              <div><dt>{t("duel_power")}</dt><dd>{Math.round(strength.strength.power * 100)}</dd></div>
              <div><dt>{t("duel_chem")}</dt><dd>{Math.round(strength.strength.chem)}</dd></div>
            </dl>
            <ul className="duel-pillars">{Object.entries(strength.strength.pillars || {}).slice(0, 5).map(([k, v]) => (
              <li key={k}><span>{k}</span><i style={{ width: `${Math.max(4, Math.min(100, Math.round((typeof v === "number" ? v : v?.score ?? 0) * 100)))}%` }} /></li>
            ))}</ul>
          </div>
        ) : <p className="ax-note">{t("duel_syn_empty")}</p>}
        {msg && <p className="duel-err" role="status">{msg}</p>}
        {error && <p className="duel-err" role="alert">{error}</p>}
        <div className="ax-actions">
          <button type="button" className="ax-btn ghost" disabled={st.sel == null} onClick={() => dispatch({ type: "release" })}>{selReleased ? t("fr_undo_release") : t("fr_release")}</button>
          <button type="button" className="ax-btn" disabled={!chk.ok || busy} onClick={() => onConfirm(chk.kept)}>{t("fr_lock_roster")}</button>
        </div>
      </aside>
    </section>
  );
}
