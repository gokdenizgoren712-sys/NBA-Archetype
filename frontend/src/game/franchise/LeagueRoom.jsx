import { useEffect, useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import GameCard from "../duel/GameCard";
import DraftScreen from "./DraftScreen";
import RosterBoard from "./RosterBoard";
import { RunMap } from "./RunScreens";
import { SeasonSim, PlayoffView, SeasonEnd } from "./SeasonScreens";
import { JokerOffer, JokerStrip } from "./JokerCards";
import { MarketPanel, TradePanel } from "./MarketTrade";
import DecisionCard from "./DecisionCard";
import { rosterKey } from "./franchiseModel";
import { secsLeft, leagueStatus } from "./leagueModel";
import { clearSession } from "../../lib/rooms";

/** Lig panosu: oyuncular (hazır/YZ/çevrimdışı) + o aşamanın sayacı. Sayaçlar sunucudan (timers, ms); burada yalnız geri sayım çizilir. */
function LeagueBar({ view, elapsed }) {
  const { t } = useLang();
  const st = leagueStatus(view);
  const left = (key) => secsLeft(view.room.timers[key], elapsed);
  return (
    <div className="fr-lg-bar" role="status" aria-live="polite">
      <ul className="fr-lg-players" aria-label={t("fr_lg_players")}>
        {view.room.players.map((p) => (
          <li key={p.team} className={`${p.team === view.room.you ? "me" : ""}${p.ai ? " ai" : ""}`}>
            <b>{p.name}</b>
            <small>{p.ai ? t("fr_lg_ai") : !p.connected ? t("fr_lg_offline") : (st.phase === "roster" || st.phase === "season_end") ? (p.ready ? t("fr_lg_ready") : t("fr_lg_not_ready")) : ""}</small>
          </li>
        ))}
      </ul>
      {st.draftClock != null && <p><b>{st.yourTurn ? t("fr_lg_draft_you") : t("fr_lg_draft_wait", { name: view.room.players[st.draftClock]?.name })}</b> · {t("fr_lg_secs", { n: left("draft_ms") ?? 0 })}</p>}
      {st.phase === "roster" && <p className="ax-note">{t("fr_lg_roster_timer", { n: left("roster_ms") ?? 0 })}</p>}
      {st.pendingDecision && <p className="ax-note">{t("fr_lg_decision_timer", { n: left("decision_ms") ?? 0 })}</p>}
      {st.phase === "playoffs" && st.inSeries && <p className="ax-note">{view.playoffs.tactic_sent ? t("fr_lg_waiting", { n: view.playoffs.waiting_for }) : t("fr_lg_tactic_timer", { n: left("tactic_ms") ?? 0 })}</p>}
      {st.phase === "season_end" && <p className="ax-note">{t("fr_lg_next_timer", { n: left("next_ms") ?? 0 })}</p>}
    </div>
  );
}

/** İnsan-insan takas kutusu: gelen/giden teklif (kalan sn), kabul/ret; yeni teklif (kendi kartın + diğer oyuncunun kartı). */
function HumanTrade({ view, elapsed, act, busy }) {
  const { t } = useLang();
  const lg = view.league;
  const others = lg.humans.filter((h) => h.team !== view.room.you);
  const [to, setTo] = useState("");
  const [give, setGive] = useState("");
  const [get, setGet] = useState("");
  const theirs = to !== "" ? lg.rosters[String(to)] || [] : [];
  const inc = lg.htrades.find((o) => o.to === view.room.you);
  const out = lg.htrades.find((o) => o.from === view.room.you);
  const name = (i) => lg.humans.find((h) => h.team === i)?.name;
  const timer = (o) => secsLeft(view.room.timers.htrade_ms[String(o.id)], elapsed);
  return (
    <section className="fr-trade fr-lg-trade" aria-label={t("fr_lg_trade_title")}>
      <p className="ax-eyebrow">{t("fr_lg_trade_title")}</p>
      <p className="ax-note">{t("fr_lg_trade_sub")}</p>
      {inc && (
        <div className="fr-offer-pair" role="alertdialog" aria-label={t("fr_lg_trade_in", { name: name(inc.from) })}>
          <p className="ax-note" style={{ flexBasis: "100%" }}>{t("fr_lg_trade_in", { name: name(inc.from) })} · {t("fr_lg_trade_left", { n: timer(inc) ?? 0 })}</p>
          <div><p className="ax-eyebrow">{t("fr_td_get")}</p><GameCard card={inc.give} size="sm" /></div>
          <span className="fr-swap" aria-hidden="true">⇄</span>
          <div><p className="ax-eyebrow">{t("fr_td_give")}</p><GameCard card={inc.get} size="sm" /></div>
          <div className="ax-actions">
            <button type="button" className="ax-btn fr-tap" disabled={busy} onClick={() => act({ type: "htrade_answer", accept: true })}>{t("fr_td_accept")}</button>
            <button type="button" className="ax-btn ghost fr-tap" disabled={busy} onClick={() => act({ type: "htrade_answer", accept: false })}>{t("fr_td_decline")}</button>
          </div>
        </div>
      )}
      {out && <p className="ax-note" role="status">{t("fr_lg_trade_out")} · {t("fr_lg_trade_left", { n: timer(out) ?? 0 })}</p>}
      {!out && (
        <div className="fr-trade-form">
          <label>{t("fr_lg_trade_to")}<select value={to} onChange={(e) => { setTo(e.target.value); setGet(""); }}><option value="" />{others.map((h) => <option key={h.team} value={h.team}>{h.name}</option>)}</select></label>
          <label>{t("fr_td_pick_card")}<select value={give} onChange={(e) => setGive(e.target.value)}><option value="" />{view.roster.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.off}/{c.dfn} · ${c.salary}</option>)}</select></label>
          <label>{t("fr_lg_trade_get")}<select value={get} onChange={(e) => setGet(e.target.value)} disabled={to === ""}><option value="" />{theirs.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.off}/{c.dfn} · ${c.salary}</option>)}</select></label>
          <button type="button" className="ax-btn fr-tap" disabled={busy || !to || !give || !get || view.trade.left < 1} onClick={() => act({ type: "htrade_propose", to: Number(to), give, get })}>{t("fr_lg_trade_send")}</button>
        </div>
      )}
    </section>
  );
}

/** Lig sonu sıralaması. */
function LeagueEnd({ view, onLeave }) {
  const { t } = useLang();
  const rk = view.league.ranking;
  return (
    <section className="ax-result fr-runend" aria-label={t("fr_lg_final")}>
      <p className="ax-eyebrow">{t("fr_lg_final")}</p>
      <h2>{t("fr_lg_winner", { name: rk[0].name })}</h2>
      <ol className="duel-rk-board fr-lg-rank">{rk.map((r, i) => <li key={r.team}><span>#{i + 1}</span><b>{r.name}</b><i>{t("fr_lg_points", { n: r.score })}</i></li>)}</ol>
      <div className="ax-actions"><button type="button" className="ax-btn fr-tap" onClick={onLeave}>{t("fr_lg_leave")}</button></div>
    </section>
  );
}

/** Lig oyun ekranı: oda `game_view` (franchise.view(me) + room meta) → mevcut Franchise bileşenleri. Eylemler oda mesajıyla (`{t:"action", v}`). */
export default function LeagueRoom({ room, send, path }) {
  const { t } = useLang();
  const view = room.game_view;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(id); }, []);
  const elapsed = Math.max(0, now - (room._at || now));
  const act = (v) => send({ t: "action", v });
  const st = leagueStatus(view);
  const leave = () => { send({ t: "leave" }); clearSession(room.code); globalThis.location.assign(path); };
  const noop = () => Promise.reject(new Error("n/a"));
  return (
    <div className="fr-league">
      <RunMap view={view} compact />
      <LeagueBar view={view} elapsed={elapsed} />
      {st.phase === "draft" && <DraftScreen key={`d${view.season}`} view={view} busy={false} canPick={st.yourTurn} onPick={(id) => act({ type: "draft_pick", id })} />}
      {st.phase === "roster" && (
        <div className="fr-hub">
          {view.joker_offer && <JokerOffer key={`jo${view.season}`} view={view} busy={false} onPick={(id, drop) => act({ type: "joker_pick", id, ...(drop ? { drop } : {}) })} />}
          {(view.jokers.length > 0 || view.joker_offer) && <JokerStrip view={view} busy={false} onDrop={(id) => act({ type: "joker_drop", id })} />}
          {st.iAmReady ? <p className="ax-note" role="status">{t("fr_lg_next_sent")}</p> : (
            <RosterBoard key={`r${view.season}:${rosterKey(view)}`} view={view} busy={false} error="" onStrength={noop} onConfirm={(order) => act({ type: "set_roster", order })} />
          )}
          {view.market && <details><summary>{t("fr_mk_title")}</summary><MarketPanel key={`m${view.season}:${view.market.bought}`} view={view} busy={false}
            onBuy={(id, drop) => act({ type: "market_buy", id, ...(drop.length ? { drop } : {}) })} /></details>}
          <details><summary>{t("fr_td_title")} · {t("fr_td_tokens", { n: view.trade.left })}</summary>
            <TradePanel key={`t${view.season}:${view.trade.left}:${view.trade.offer ? 1 : 0}`} view={view} busy={false}
              onPropose={(give, team) => act({ type: "trade_propose", give, team })} onAnswer={(ok) => act({ type: ok ? "trade_accept" : "trade_decline" })} /></details>
          <details open={view.league.htrades.length > 0}><summary>{t("fr_lg_trade_title")}</summary><HumanTrade view={view} elapsed={elapsed} act={act} busy={false} /></details>
        </div>
      )}
      {st.phase === "regular" && view.jokers.length > 0 && <JokerStrip view={view} busy={false} />}
      {st.phase === "regular" && view.pending_decision && <DecisionCard view={view} busy={false} onChoose={(choice, id) => act({ type: "decision_choose", choice, ...(id ? { id } : {}) })} />}
      {st.phase === "regular" && <SeasonSim view={view} busy onSim={() => {}} onSimAll={() => {}} />}
      {(st.phase === "playoffs" || st.phase === "season_end") && <PlayoffView view={view} busy={view.playoffs?.tactic_sent} onTactic={(tactic) => act({ type: "series_tactic", tactic })} />}
      {st.phase === "season_end" && <SeasonEnd view={view} busy={view.room.next_acked} last={view.season >= view.seasons} onNext={() => act({ type: "next_season" })} />}
      {st.phase === "finished" && <LeagueEnd view={view} onLeave={leave} />}
    </div>
  );
}
