import { useMemo, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import useMediaQuery from "../../hooks/useMediaQuery";
import GameCard from "./GameCard";
import TeamBadge from "./TeamBadge";
import { CLASS_GROUPS, RARITIES, LEVELS, DECK_SIZE, salaryBar, canAdd, classMix, filterCards, deckProblems } from "./duelModel";

const CLASS_LABEL = { carrier: "Ball handler", finisher: "Finisher", defense: "Defense", system: "System" };

function Row({ c, onAdd, reason, inDeck }) {
  return (
    <li className={`duel-row r-${c.rarity}${inDeck ? " in" : ""}`}>
      <span className="duel-row-main"><strong>{c.name}</strong><small>{c.season} · {c.primary_arch} · {CLASS_LABEL[c.class_group]}</small></span>
      <span className="duel-row-stats" aria-label="Offense, defense, chemistry">{c.off}/{c.dfn}/{c.chem}</span>
      <span className="duel-row-sal">${c.salary}</span>
      <button type="button" className="ax-btn ghost duel-add" disabled={!!reason || inDeck} onClick={() => onAdd(c)} aria-label={`Add ${c.name}`}>{inDeck ? "✓" : "+"}</button>
    </li>
  );
}

export default function DeckBuilder({ seasons, season, onSeason, pool, loading, deck, onAdd, onRemove, onClear, cap, minSalary, presets, onPreset, level, onLevel,
  strength, onStart, starting, error, startLabel, hideLevel = false }) {
  const { t } = useLang();
  const mobile = useMediaQuery("(max-width: 640px)");
  const [group, setGroup] = useState(""); const [rarity, setRarity] = useState(""); const [q, setQ] = useState("");
  const shown = useMemo(() => filterCards(pool, { group, rarity, q }).slice(0, mobile ? 120 : 90), [pool, group, rarity, q, mobile]);
  const bar = salaryBar(deck, cap); const mix = classMix(deck); const problems = deckProblems(deck, cap);
  const ids = new Set(deck.map((c) => c.id));
  const ready = problems.length === 0;
  const lineupIds = new Set(strength?.lineup || []);

  return (
    <div className="duel-build">
      <section className="duel-pool" aria-label={t("duel_pool")}>
        <div className="duel-filters">
          <label>{t("duel_season")}
            <select value={season} onChange={(e) => onSeason(e.target.value)}>{seasons.map((s) => <option key={s} value={s}>{s}</option>)}</select>
          </label>
          <label>{t("duel_class")}
            <select value={group} onChange={(e) => setGroup(e.target.value)}><option value="">{t("duel_all")}</option>{CLASS_GROUPS.map((g) => <option key={g} value={g}>{CLASS_LABEL[g]}</option>)}</select>
          </label>
          <label>{t("duel_rarity")}
            <select value={rarity} onChange={(e) => setRarity(e.target.value)}><option value="">{t("duel_all")}</option>{RARITIES.map((r) => <option key={r} value={r}>{r}</option>)}</select>
          </label>
          <label className="grow">{t("duel_search")}
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("duel_search_ph")} />
          </label>
        </div>
        {loading ? <p className="ax-note" role="status">{t("duel_loading")}</p> : shown.length === 0 ? <p className="ax-note">{t("duel_no_cards")}</p> : mobile ? (
          <ul className="duel-list">{shown.map((c) => <Row key={c.id} c={c} inDeck={ids.has(c.id)} reason={canAdd(deck, c, cap, minSalary)} onAdd={onAdd} />)}</ul>
        ) : (
          <div className="duel-cards">
            {shown.map((c) => { const why = canAdd(deck, c, cap, minSalary); return (
              <GameCard key={c.id} card={c} size="sm" selected={ids.has(c.id)} disabled={!!why && !ids.has(c.id)} onClick={() => (ids.has(c.id) ? onRemove(c) : onAdd(c))} />
            ); })}
          </div>
        )}
      </section>

      <aside className="duel-side" aria-label={t("duel_your_deck")}>
        <h2>{t("duel_your_deck")} <small>{deck.length}/{DECK_SIZE}</small></h2>
        <div className={`duel-salary${bar.over ? " over" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={cap} aria-valuenow={bar.spent} aria-label={t("duel_salary")}>
          <div className="duel-salary-fill" style={{ width: `${bar.pct}%` }} />
          <span>{t("duel_salary")}: ${bar.spent} / ${cap} · {t("duel_left")} ${bar.left}</span>
        </div>
        <div className="duel-mix" aria-label={t("duel_class_mix")}>
          {CLASS_GROUPS.map((g) => <span key={g} className={`duel-chip g-${g}`}>{CLASS_LABEL[g]} <b>{mix[g]}</b></span>)}
        </div>
        <ol className="duel-slots">
          {Array.from({ length: DECK_SIZE }, (_, i) => deck[i] ? (
            <li key={deck[i].id} className={lineupIds.has(deck[i].id) ? "best" : ""}>
              <button type="button" className="duel-slot full" onClick={() => onRemove(deck[i])} aria-label={`Remove ${deck[i].name}`}>
                <b>{deck[i].name}</b><small>${deck[i].salary}</small>
              </button>
            </li>
          ) : <li key={`e${i}`}><span className="duel-slot empty">{i + 1}</span></li>)}
        </ol>
        {strength?.strength && (
          <div className="duel-best" aria-live="polite">
            <p className="ax-eyebrow">{t("duel_best_five")}</p>
            <p>{t("duel_fit")}: <b>×{strength.strength.mult.toFixed(2)}</b> · {t("duel_power")} <b>{Math.round(strength.strength.power * 100)}</b> · {t("duel_chem")} <b>{Math.round(strength.strength.chem)}</b></p>
          </div>
        )}
        <div className="duel-presets">
          <p className="ax-eyebrow">{t("duel_presets")}</p>
          {presets.map((p) => (
            <button key={p.id} type="button" className="duel-preset" onClick={() => onPreset(p)} title={p.blurb}>
              <TeamBadge team={p.team} size={28} /><span><b>{p.name}</b><small>${p.salary}</small></span>
            </button>
          ))}
        </div>
        {!hideLevel && <div className="duel-level" role="group" aria-label={t("duel_difficulty")}>
          {LEVELS.map((l) => <button key={l} type="button" className={level === l ? "on" : ""} aria-pressed={level === l} onClick={() => onLevel(l)}>{t(`duel_level_${l}`)}</button>)}
        </div>}
        {error && <p className="duel-err" role="alert">{error}</p>}
        <div className="ax-actions">
          <button type="button" className="ax-btn" disabled={!ready || starting} onClick={onStart}>{starting ? t("duel_starting") : (startLabel || t("duel_start"))}</button>
          <button type="button" className="ax-btn ghost" disabled={!deck.length} onClick={onClear}>{t("duel_clear")}</button>
        </div>
        {!ready && deck.length > 0 && <p className="ax-note">{problems.includes("size") ? `${t("duel_need")} ${DECK_SIZE - deck.length} ${t("duel_more")}` : t("duel_over_cap")}</p>}
      </aside>
    </div>
  );
}
