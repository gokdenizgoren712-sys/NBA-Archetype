import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import GameCard from "../duel/GameCard";
import { signPlan, signCheck, tradeTargets } from "./franchiseModel";

/** Serbest oyuncu pazarı: 5 kart vitrin (sm), sezonda 1 imza; kadro doluysa bırakılacak kartları seç. */
export function MarketPanel({ view, busy, onBuy }) {
  const { t } = useLang();
  const mk = view.market;
  const [pick, setPick] = useState(null);
  const [drops, setDrops] = useState([]);
  const plan = pick ? signPlan(view, pick) : null;
  const chk = pick ? signCheck(view, pick, drops) : null;
  const toggle = (id) => setDrops((d) => (d.includes(id) ? d.filter((x) => x !== id) : [...d, id]));
  const cancel = () => { setPick(null); setDrops([]); };
  return (
    <section className="fr-market" aria-label={t("fr_mk_title")}>
      <p className="ax-eyebrow">{t("fr_mk_title")}</p>
      <p className="ax-note">{mk.bought ? t("fr_mk_signed") : t("fr_mk_sub")}</p>
      <div className="fr-market-row">
        {mk.cards.map((c) => (
          <div key={c.id} className="fr-market-item">
            <GameCard card={c} size="sm" selected={pick?.id === c.id} disabled={mk.bought} />
            <button type="button" className="ax-btn ghost fr-tap" disabled={busy || mk.bought} onClick={() => { setPick(c); setDrops([]); }}>{t("fr_mk_sign")} · ${c.salary}</button>
          </div>
        ))}
      </div>
      {pick && !mk.bought && (
        <div className="fr-sign" role="group" aria-label={t("fr_mk_sign")}>
          {plan.need > 0 && <p className="ax-note">{t("fr_mk_release", { n: plan.need })} · {t("fr_mk_release_pick")}</p>}
          {plan.need > 0 && <div className="fr-chips">{view.roster.map((c) => <button key={c.id} type="button" className="fr-chip-btn fr-tap" aria-pressed={drops.includes(c.id)} onClick={() => toggle(c.id)}>{c.name} · ${c.salary}</button>)}</div>}
          {chk && !chk.ok && chk.reason === "over_cap" && <p className="duel-err" role="status">{t("fr_mk_over_cap")} (${chk.spent} / ${view.cap})</p>}
          <div className="ax-actions">
            <button type="button" className="ax-btn fr-tap" disabled={busy || !chk?.ok} onClick={async () => { await onBuy(pick.id, drops); cancel(); }}>{plan.need > 0 ? t("fr_mk_confirm") : t("fr_mk_sign")}</button>
            <button type="button" className="ax-btn ghost fr-tap" onClick={cancel}>{t("fr_mk_cancel")}</button>
          </div>
        </div>
      )}
    </section>
  );
}

/** Takas: oyuncu kartı + AI takımı seç → sunucu teklif döner; yan yana (veriliyor / alınıyor), Accept / Decline. */
export function TradePanel({ view, busy, onPropose, onAnswer }) {
  const { t } = useLang();
  const tr = view.trade;
  const [give, setGive] = useState("");
  const [team, setTeam] = useState("");
  const targets = tradeTargets(view);
  const ready = give && team !== "" && tr.left > 0;
  return (
    <section className="fr-trade" aria-label={t("fr_td_title")}>
      <p className="ax-eyebrow">{t("fr_td_title")} · {t("fr_td_tokens", { n: tr.left })}</p>
      <p className="ax-note">{t("fr_td_sub")}</p>
      {tr.offer ? (
        <div className="fr-offer-pair" role="group" aria-label={t("fr_td_title")}>
          <div><p className="ax-eyebrow">{t("fr_td_give")}</p><GameCard card={tr.offer.give} size="sm" /></div>
          <span className="fr-swap" aria-hidden="true">⇄</span>
          <div><p className="ax-eyebrow">{t("fr_td_get")}</p><GameCard card={tr.offer.get} size="sm" /></div>
          <div className="ax-actions">
            <button type="button" className="ax-btn fr-tap" disabled={busy} onClick={() => onAnswer(true)}>{t("fr_td_accept")}</button>
            <button type="button" className="ax-btn ghost fr-tap" disabled={busy} onClick={() => onAnswer(false)}>{t("fr_td_decline")}</button>
          </div>
        </div>
      ) : (
        <div className="fr-trade-form">
          <label>{t("fr_td_pick_card")}
            <select value={give} onChange={(e) => setGive(e.target.value)} disabled={tr.left < 1}><option value="" />{view.roster.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.off}/{c.dfn} · ${c.salary}</option>)}</select>
          </label>
          <label>{t("fr_td_pick_team")}
            <select value={team} onChange={(e) => setTeam(e.target.value)} disabled={tr.left < 1}><option value="" />{targets.map((x) => <option key={x.team} value={x.team}>{x.name} ({x.rating})</option>)}</select>
          </label>
          <button type="button" className="ax-btn fr-tap" disabled={busy || !ready} onClick={() => onPropose(give, Number(team))}>{t("fr_td_ask")}</button>
          {tr.left < 1 && <p className="ax-note">{t("fr_td_used")}</p>}
          {tr.no_offer && <p className="ax-note" role="status">{t("fr_td_none")}</p>}
        </div>
      )}
    </section>
  );
}
