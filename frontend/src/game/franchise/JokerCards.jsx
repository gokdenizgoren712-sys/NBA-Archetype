import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { jokerEffect, jokerWho, RARITY_KEY } from "./franchiseModel";

/** Joker kartı: oyuncu kartından AYRI, sade bir kart (nadirlik çerçevesi Basic/Advanced/Legendary). Değerler sunucudan. */
export function JokerCard({ joker, selected = false, onClick, children, compact = false }) {
  const { t } = useLang();
  const eff = jokerEffect(joker);
  const state = joker.active == null ? "" : joker.active ? "on" : "off";
  const Tag = onClick ? "button" : "div";
  return (
    <Tag type={onClick ? "button" : undefined} className={`fr-joker r-${joker.rarity}${selected ? " sel" : ""}${state ? ` ${state}` : ""}${compact ? " compact" : ""}`} onClick={onClick} aria-pressed={onClick ? selected : undefined}>
      <span className="fr-joker-rar">{t(RARITY_KEY[joker.rarity])}{joker.active != null && <b>{joker.active ? t("fr_jk_active") : t("fr_jk_passive")}</b>}</span>
      <strong>{joker.name}</strong>
      <small className="fr-joker-eff">{t(eff.key, eff.p)}</small>
      {!compact && <small className="fr-joker-text">{joker.text}</small>}
      {children}
    </Tag>
  );
}

/** Joker teklifi (draft sonrası): 3 kart, biri alınır. Slotlar doluysa önce atılacak joker seçilir. */
export function JokerOffer({ view, busy, onPick }) {
  const { t } = useLang();
  const [sel, setSel] = useState(null);
  const full = view.jokers.length >= view.joker_slots;
  const [drop, setDrop] = useState(null);
  return (
    <section className="fr-jokers fr-offer" aria-label={t("fr_jk_offer")}>
      <p className="ax-eyebrow">{t("fr_jk_offer")}</p>
      <p className="ax-note">{t("fr_jk_offer_sub")}</p>
      <div className="fr-joker-row">
        {view.joker_offer.map((j) => <JokerCard key={j.id} joker={j} selected={sel === j.id} onClick={() => setSel(j.id)} />)}
      </div>
      {full && sel && (
        <div className="fr-joker-drop" role="group" aria-label={t("fr_jk_full")}>
          <p className="ax-note">{t("fr_jk_full")}</p>
          <div className="fr-joker-row">{view.jokers.map((j) => <JokerCard key={j.id} joker={j} compact selected={drop === j.id} onClick={() => setDrop(j.id)} />)}</div>
        </div>
      )}
      <div className="ax-actions">
        <button type="button" className="ax-btn" disabled={busy || !sel || (full && !drop)} onClick={() => onPick(sel, full ? drop : undefined)}>{t("fr_jk_pick")}</button>
      </div>
    </section>
  );
}

/** Slot şeridi (≤5): sahip olunan jokerler, aktif/pasif + etkilenen kartlar; "At" düğmesi. */
export function JokerStrip({ view, busy, onDrop }) {
  const { t } = useLang();
  const slots = Array.from({ length: view.joker_slots }, (_, i) => view.jokers[i] || null);
  return (
    <section className="fr-jokers fr-strip" aria-label={t("fr_jk_title")}>
      <p className="ax-eyebrow">{t("fr_jk_title")} · {t("fr_jk_slots", { n: view.jokers.length, max: view.joker_slots })}</p>
      <div className="fr-joker-row slots">
        {slots.map((j, i) => j ? (
          <div key={j.id} className="fr-slot full">
            <JokerCard joker={j} compact />
            {j.active && jokerWho(j, view.roster).length > 0 && <small className="fr-joker-who">{t("fr_jk_affects", { names: jokerWho(j, view.roster).join(", ") })}</small>}
            {onDrop && <button type="button" className="ax-btn ghost fr-joker-x" disabled={busy} onClick={() => onDrop(j.id)}>{t("fr_jk_drop")}</button>}
          </div>
        ) : <div key={`e${i}`} className="fr-slot empty"><span>{t("fr_jk_empty")}</span></div>)}
      </div>
    </section>
  );
}
