import { useLang } from "../../contexts/LanguageContext";
import GameCard from "../duel/GameCard";
import { decisionButtons, DECISION_TITLE, DECISION_BODY } from "./franchiseModel";

/** Karar anı: sim duraklar; durum + seçenek düğmeleri. Çözülmeden "Sim" kapalı (üst bileşen). Süre/sonuç bilgisi gösterilmez (sunucu da vermez). */
export default function DecisionCard({ view, busy, onChoose }) {
  const { t } = useLang();
  const pd = view.pending_decision;
  const btns = decisionButtons(pd);
  const cards = pd.kind === "injury" ? [pd.card] : pd.kind === "chem" ? pd.cards : [];
  return (
    <section className="fr-decision" role="alertdialog" aria-labelledby="fr-dc-title" aria-describedby="fr-dc-body">
      <p className="ax-eyebrow" id="fr-dc-title">{t(DECISION_TITLE[pd.kind])}</p>
      <p id="fr-dc-body">{t(DECISION_BODY[pd.kind])}</p>
      {cards.length > 0 && <div className="fr-dc-cards">{cards.map((c) => <GameCard key={c.id} card={c} size="sm" />)}</div>}
      {pd.kind === "deadline" && (
        <div className="fr-offer-pair">
          <div><p className="ax-eyebrow">{t("fr_td_give")}</p><GameCard card={pd.give} size="sm" /></div>
          <span className="fr-swap" aria-hidden="true">⇄</span>
          <div><p className="ax-eyebrow">{t("fr_td_get")}</p><GameCard card={pd.get} size="sm" /></div>
        </div>
      )}
      <p className="ax-note">{pd.kind === "injury" ? t("fr_dc_hint_injury") : pd.kind === "chem" ? t("fr_dc_hint_chem") : ""}</p>
      <div className="fr-dc-buttons">
        {btns.map((b) => (
          <button key={`${b.choice}${b.id || ""}`} type="button" className="ax-btn fr-tap" disabled={busy} onClick={() => onChoose(b.choice, b.id)}>{t(b.labelKey, b.card ? { name: b.card.name } : undefined)}</button>
        ))}
      </div>
    </section>
  );
}
