import { useReducer } from "react";
import { useLang } from "../../contexts/LanguageContext";
import GameCard from "../duel/GameCard";
import { initialDraft, draftReducer } from "./franchiseModel";

/** Draft: 3 çaylak adayı (lg kart). Karta dokununca çevrilir → comparables ipucu (gerçek gelişim gizli); "Draft" seçer. Mobil: kaydırılan tek kart. */
export default function DraftScreen({ view, onPick, busy, canPick = true }) {
  const { t } = useLang();
  const [st, dispatch] = useReducer((s, a) => draftReducer(s, a, view).state, initialDraft());
  const cands = view.draft?.candidates || [];
  const tierKey = (tier) => `fr_tier_${String(tier).replace(/ /g, "_")}`;
  return (
    <section className="fr-draft" aria-label={t("fr_draft_title")}>
      <p className="ax-note">{t("fr_draft_sub")}</p>
      <div className="fr-cands" role="list">
        {cands.map(({ card, hint, taken }, i) => (
          <div key={card.id} role="listitem" className={`fr-cand${st.flipped === card.id ? " flipped" : ""}`}>
            <div className="fr-flip">
              <div className="fr-face front">
                <GameCard card={card} size="lg" glow={card.rarity === "legend"} className="fr-in" onClick={() => dispatch({ type: "flip", id: card.id })} />
              </div>
              <div className="fr-face back" aria-hidden={st.flipped !== card.id}>
                <p className="ax-eyebrow">{t("fr_scouting")}</p>
                <p className="fr-hint-tier">{t(tierKey(hint.tier))}</p>
                <p className="fr-hint-note">{hint.note}</p>
                {hint.comps?.length > 0 && (
                  <ul className="fr-comps">{hint.comps.map((c) => <li key={c.name}><b>{c.name}</b><small>{c.entry_season} · {c.outcome}</small></li>)}</ul>
                )}
                <button type="button" className="ax-btn ghost" onClick={() => dispatch({ type: "flip", id: card.id })}>{t("fr_flip_back")}</button>
              </div>
            </div>
            <div className="fr-cand-actions">
              <button type="button" className="ax-btn ghost" aria-label={`${t("fr_scout")} ${card.name}`} onClick={() => dispatch({ type: "flip", id: card.id })}>{t("fr_scout")}</button>
              <button type="button" className="ax-btn" disabled={busy || !!taken || !canPick} onClick={() => onPick(card.id)} aria-label={`${t("fr_draft_btn")} ${card.name}`}>{t("fr_draft_btn")}</button>
            </div>
            <span className="fr-cand-n" aria-hidden="true">{i + 1}/{cands.length}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
