import { useEffect, useLayoutEffect, useRef } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq } from "../../lib/arcade";
import { clearSession } from "../../lib/rooms";
import MatchBoard from "./MatchBoard";
import { deckMessage, moveMessage, onlineBanner, deckProblems, salaryBar, oppFor, ratingChange } from "./duelModel";

/** Lobi: oda için deste seçimi (kayıtlı deste ya da hazır deste) + iki tarafın "deck ready" durumu. Deste sunucuya
 *  yalnız kart id'leri olarak gider (içerik sunucuda doğrulanır); rakibin destesi lobide de görünmez. */
export function DeckPicker({ room, send, deck, presets, choice, onChoice, onEdit, cap }) {
  const { t } = useLang();
  const mine = room.game_view?.my_deck || [];
  const ready = room.game_view?.deck_ready || {};
  const valid = deck.length > 0 && deckProblems(deck, cap).length === 0;
  const opts = [...(valid ? [{ id: "mine", name: t("duel_my_deck"), cards: deck }] : []), ...presets.map((p) => ({ id: p.id, name: p.name, cards: p.cards }))];
  const pick = opts.find((o) => o.id === choice) || opts[0];
  const ids = pick ? pick.cards.map((c) => c.id) : null;
  const key = ids ? ids.join("|") : "";
  const sent = useRef("");
  useEffect(() => {                       // seçim değişince (ya da ilk açılışta, sunucuda deste yokken) gönder
    if (ids && sent.current !== key && mine.join("|") !== key) { sent.current = key; send(deckMessage(ids)); }
  }, [key, mine.join("|")]);   // eslint-disable-line react-hooks/exhaustive-deps
  const bar = pick ? salaryBar(pick.cards, cap) : null;
  return (
    <div className="duel-roomdeck" aria-label={t("duel_room_deck")}>
      <p className="ax-eyebrow">{t("duel_room_deck")}</p>
      {opts.length === 0 ? <p className="ax-note">{t("duel_no_deck")}</p> : (
        <div className="duel-roomdeck-pick">
          <select value={pick?.id} onChange={(e) => onChoice(e.target.value)} aria-label={t("duel_room_deck")}>{opts.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
          {bar && <span className="duel-roomdeck-sal">${bar.spent} / ${cap}</span>}
          <button type="button" className="ax-btn ghost" onClick={onEdit}>{t("duel_edit_deck_btn")}</button>
        </div>
      )}
      <ul className="duel-roomdeck-ready">
        {room.players.map((p) => <li key={p.pid} className={ready[p.pid] ? "ok" : ""}>{p.name}{p.pid === room.you ? ` (${t("duel_you")})` : ""}: {ready[p.pid] ? t("duel_deck_ready") : t("duel_deck_waiting")}</li>)}
      </ul>
    </div>
  );
}

/** Online maç: sunucudan gelen `room.game_view` (match.view + oda meta) → MatchBoard; hamleler oda mesajıyla gider. */
export function OnlineMatch({ room, send, msLeft, path }) {
  const { t } = useLang();
  const view = room.game_view;
  useLayoutEffect(() => {                  // maç sahası kompakt yerleşim (başlık gizli): sayfa kabuğuna sınıf ekle/çıkar
    const el = document.querySelector(".ax.duel");
    el?.classList.add("duel-play");
    return () => el?.classList.remove("duel-play");
  }, []);
  const b = onlineBanner(view, msLeft);
  const rc = view.phase === "done" ? ratingChange(view) : null;
  const leave = () => { clearSession(room.code); globalThis.location.assign(path); };
  const banner = (
    <div className="duel-online" role="status" aria-live="polite">
      {b.secs != null && <span className={`duel-timer${b.mine ? " mine" : ""}`}>{b.mine ? t("duel_your_move") : t("duel_opp_move")}: <b>{b.secs}s</b></span>}
      {b.oppAi && <span className="duel-pill ai">{t("duel_ai_opp")}</span>}
      {b.youAi && <span className="duel-pill ai">{t("duel_ai_you")}</span>}
      {!b.oppOnline && !b.oppAi && <span className="duel-pill off">{t("duel_opp_offline")}</span>}
      {rc && <span className={`duel-pill rating${rc.up ? " up" : rc.down ? " down" : ""}`}>{t("duel_rk_delta", { delta: rc.label, after: rc.after })}</span>}
    </div>
  );
  return (
    <MatchBoard view={view} opponent={oppFor(view)} onMove={(mv) => send(moveMessage(mv))} busy={false} error=""
      onStrength={(ids) => arcadeReq("POST", "/duel/strength", { body: { card_ids: ids } })} onAgain={leave} onEdit={leave} banner={banner} />
  );
}
