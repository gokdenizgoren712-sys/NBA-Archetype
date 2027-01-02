import PlayerCard from "../../components/PlayerCard";
import { useLang } from "../../contexts/LanguageContext";
import { LockIcon } from "../GameIcons";
import { toCardProps, fatigueLabel } from "./duelModel";

/** PlayerCard (oyun modu) + oyun üstü göstergeleri: yorgunluk, faul jetonu, kilit, oturan kart.
    Yeni kart çizilmez; tüm değerler sunucudan (card dict). */
export default function GameCard({ card, size = "sm", selected = false, disabled = false, hidden = false, onClick, fatigue, fouls = 0, locked = false, glow = false,
  draggable = false, onDragStart, onDragOver, onDrop, tag, className = "" }) {
  const { t } = useLang();
  const { player, game } = toCardProps(card);
  const fat = fatigueLabel(fatigue);
  return (
    <div className={`duel-gc ${className}`} draggable={draggable || undefined} onDragStart={onDragStart} onDragOver={onDragOver} onDrop={onDrop}
      data-card={card.id}>
      <PlayerCard player={player} size={size} interactive={false} selected={selected} disabled={disabled} hidden={hidden} onClick={onClick ? () => onClick(card) : undefined}
        game={{ ...game, glow }} />
      <div className="duel-gc-over" aria-hidden="true">
        {fat && <span className="duel-pill fat" title={t("duel_tip_fatigue")}>{fat}</span>}
        {fouls > 0 && <span className="duel-pill foul" title={t("duel_tip_fouls")}>{"●".repeat(fouls)}</span>}
        {locked && <span className="duel-pill lock" title={t("duel_tip_lock")}><LockIcon size={12} /></span>}
        {tag && <span className="duel-pill tag">{tag}</span>}
      </div>
    </div>
  );
}
