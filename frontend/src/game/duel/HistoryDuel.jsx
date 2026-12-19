import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq, newSeed } from "../../lib/arcade";
import MatchBoard from "./MatchBoard";
import GameCard from "./GameCard";
import { deckProblems, parseGuestLadder, rungState } from "./duelModel";

const LS = "pa_duel_hist_v1";
const msg = (e, fb) => (e?.message && !/^Request failed/.test(e.message) ? e.message : fb);
const readGuest = () => { try { return parseGuestLadder(localStorage.getItem(LS)); } catch { return null; } };
const writeGuest = (v) => { try { localStorage.setItem(LS, JSON.stringify(v)); } catch { /* özel mod */ } };

/** Tarih modu: 10 şampiyon basamağı (şehir + sezon, logo yok). Girişli ilerleme sunucuda; misafir ilerlemesi yalnız bu tarayıcıda (sunucu doğrulamaz). */
export default function HistoryDuel({ deck, presets, cap, choice, onChoice, onEdit }) {
  const { t } = useLang();
  const { isLoggedIn } = useAuth();
  const [lad, setLad] = useState(null);
  const [sel, setSel] = useState(0);
  const [match, setMatch] = useState(null);
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      let g = null;
      if (!isLoggedIn) { g = readGuest() || { seed: newSeed(10), unlocked: 0 }; writeGuest(g); }
      const r = await arcadeReq("GET", "/duel/history/ladder", { params: g ? { seed: g.seed } : {} });
      const unlocked = g ? g.unlocked : r.unlocked;
      setLad({ ...r, unlocked, completed: g ? g.unlocked >= r.rungs.length : r.completed, rungs: r.rungs.map((x) => ({ ...x, locked: x.rung > unlocked })) });
      setSel((s) => Math.min(s, Math.max(0, Math.min(unlocked, r.rungs.length - 1)))); setErr("");
    } catch (e) { setErr(msg(e, t("duel_err_load"))); }
  }, [isLoggedIn, t]);
  useEffect(() => { queueMicrotask(load); }, [load]);

  const opts = [...(deck.length ? [{ id: "mine", name: t("duel_my_deck"), cards: deck }] : []), ...presets.map((p) => ({ id: p.id, name: p.name, cards: p.cards }))];
  const pick = opts.find((o) => o.id === choice) || opts[0];
  const problems = pick ? deckProblems(pick.cards, cap) : ["none"];

  const start = async () => {
    setBusy(true); setErr("");
    try {
      const body = { rung: sel, deck: pick.cards.map((c) => c.id), ...(isLoggedIn ? {} : { seed: lad.seed, unlocked: lad.unlocked }) };
      setMatch(await arcadeReq("POST", "/duel/history/start", { body }));
    } catch (e) { setErr(msg(e, t("duel_err_start"))); } finally { setBusy(false); }
  };
  const move = async (mv) => {
    if (!match || busy) return;
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", `/duel/history/${match.match_id}/move`, { body: { move: mv } });
      setMatch((m) => ({ ...m, ...r }));
      if (r.result && !isLoggedIn && r.result.won) writeGuest({ seed: lad.seed, unlocked: Math.max(lad.unlocked, r.result.rung + 1) });
    } catch (e) { setErr(msg(e, t("duel_err_move"))); } finally { setBusy(false); }
  };
  const previewStrength = useCallback((ids) => arcadeReq("POST", "/duel/strength", { body: { card_ids: ids } }), []);
  const back = () => { setMatch(null); load(); };

  if (!lad) return <p className="ax-note" role={err ? "alert" : "status"}>{err || t("duel_loading")}</p>;
  if (match) {
    const r = match.result;
    const banner = r ? <p className="duel-daily-result" role="status"><b>{r.won ? (r.completed ? t("duel_hist_complete") : t("duel_hist_won", { label: match.label })) : t("duel_hist_lost")}</b></p> : null;
    return <MatchBoard view={match.view} opponent={match.opponent} onMove={move} onStrength={previewStrength} busy={busy} error={err} banner={banner} onAgain={back} onEdit={back} />;
  }
  const cur = lad.rungs[sel];
  return (
    <section className="ax-result duel-hist" aria-label={t("duel_tab_history")}>
      <p className="ax-note">{t("duel_hist_intro")}</p>
      {!isLoggedIn && <p className="ax-note">{t("duel_hist_guest")}</p>}
      {lad.completed && <p role="status"><b>{t("duel_hist_complete")}</b></p>}
      <ol className="duel-ladder" aria-label={t("duel_tab_history")}>
        {lad.rungs.map((r) => {
          const s = rungState(r.rung, lad.unlocked, lad.completed);
          return (
            <li key={r.rung} className={`${s}${sel === r.rung ? " sel" : ""}`}>
              <button type="button" disabled={s === "locked"} aria-pressed={sel === r.rung} onClick={() => setSel(r.rung)}>
                <span className="duel-mono" aria-hidden="true">{r.monogram}</span>
                <span className="duel-hist-name"><b>{r.label}</b><small>{t("duel_hist_rung", { n: r.rung + 1 })} · {t("duel_hist_power", { n: Math.round(r.power) })}</small></span>
                <em>{s === "locked" ? t("duel_hist_locked") : s === "done" ? t("duel_hist_done") : t("duel_hist_current")}</em>
              </button>
            </li>
          );
        })}
      </ol>
      {cur && !cur.locked && (
        <div className="duel-hist-preview">
          <p className="ax-eyebrow">{cur.label} · {t("duel_hist_five")}</p>
          <div className="duel-cards">{cur.five.map((c) => <GameCard key={c.id} card={c} size="sm" />)}</div>
          {cur.filled > 0 && <p className="ax-note">{t("duel_hist_filled", { n: cur.filled })}</p>}
        </div>
      )}
      <div className="duel-roomdeck" aria-label={t("duel_rk_deck")}>
        {opts.length === 0 ? <p className="ax-note">{t("duel_no_deck")}</p> : (
          <div className="duel-roomdeck-pick">
            <select value={pick?.id} onChange={(e) => onChoice(e.target.value)} aria-label={t("duel_rk_deck")}>{opts.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
            <button type="button" className="ax-btn ghost" onClick={onEdit}>{t("duel_edit_deck_btn")}</button>
          </div>
        )}
        <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy || problems.length > 0 || !cur || cur.locked} onClick={start}>{cur ? t("duel_hist_challenge", { label: cur.label }) : ""}</button></div>
      </div>
      {err && <p className="ax-note" role="alert">{err}</p>}
    </section>
  );
}
