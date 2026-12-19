import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq } from "../../lib/arcade";
import DeckBuilder from "./DeckBuilder";
import MatchBoard from "./MatchBoard";
import TeamBadge from "./TeamBadge";
import { canAdd, marginLabel } from "./duelModel";

const msg = (e, fb) => (e?.message && !/^Request failed/.test(e.message) ? e.message : fb);

/** Günlük meydan okuma: herkese aynı 40 kart + aynı rakip; günde tek deneme. Tüm kural/değer sunucuda (replay ile doğrulanır). */
export default function DailyDuel() {
  const { t } = useLang();
  const { isLoggedIn } = useAuth();
  const [today, setToday] = useState(null);
  const [board, setBoard] = useState(null);
  const [deck, setDeck] = useState([]);
  const [match, setMatch] = useState(null);
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [td, bd] = await Promise.all([arcadeReq("GET", "/duel/daily/today"), arcadeReq("GET", "/duel/daily/board")]);
      setToday(td); setBoard(bd); setErr("");
    } catch (e) { setErr(msg(e, t("duel_err_load"))); }
  }, [t]);
  useEffect(() => { queueMicrotask(load); }, [load]);

  const start = async () => {
    setBusy(true); setErr("");
    try { setMatch(await arcadeReq("POST", "/duel/daily/start", { body: { deck: deck.map((c) => c.id) } })); }
    catch (e) { setErr(msg(e, t("duel_err_start"))); } finally { setBusy(false); }
  };
  const move = async (mv) => {
    if (!match || busy) return;
    setBusy(true); setErr("");
    try {
      const r = await arcadeReq("POST", `/duel/daily/${match.match_id}/move`, { body: { move: mv } });
      setMatch((m) => ({ ...m, ...r }));
    } catch (e) { setErr(msg(e, t("duel_err_move"))); } finally { setBusy(false); }
  };
  const previewStrength = useCallback((ids) => arcadeReq("POST", "/duel/strength", { body: { card_ids: ids } }), []);
  const back = () => { setMatch(null); setDeck([]); load(); };

  if (!today) return <p className="ax-note" role={err ? "alert" : "status"}>{err || t("duel_loading")}</p>;
  const res = match?.result;
  if (match) {
    const banner = res ? <p className="duel-daily-result" role="status"><b>{t("duel_daily_result", { diff: marginLabel(res.score), rank: res.rank, total: res.total })}</b> · {t("duel_daily_seed_note")}</p> : null;
    return <MatchBoard view={match.view} opponent={match.opponent} onMove={move} onStrength={previewStrength} busy={busy} error={err} banner={banner} onAgain={back} onEdit={back} />;
  }

  const p = today.played;
  const opp = <div className="duel-daily-opp"><TeamBadge team={today.opponent} size={44} /><span><small>{t("duel_daily_opp")}</small><b>{today.opponent.name}</b></span></div>;
  const boardView = (
    <div className="duel-rk-board">
      <p className="ax-eyebrow">{t("duel_daily_board")}</p>
      {!board || board.entries.length === 0 ? <p className="ax-note">{t("duel_daily_board_empty")}</p> : (
        <ol>{board.entries.map((e) => <li key={e.rank}><span>#{e.rank}</span><b>{e.name}</b><i>{marginLabel(e.score)}</i></li>)}</ol>
      )}
    </div>
  );
  if (p) {
    return (
      <section className="ax-result duel-daily" aria-label={t("duel_tab_daily")}>
        {opp}
        <p><b>{t("duel_daily_played")}</b></p>
        <p>{t("duel_daily_result", { diff: marginLabel(p.score), rank: p.rank, total: p.total })}</p>
        <p className="ax-note">{t("duel_daily_next")} {t("duel_daily_seed_note")}</p>
        {boardView}
      </section>
    );
  }
  const minSalary = Math.min(...today.pool.map((c) => c.salary));
  const add = (c) => { const why = canAdd(deck, c, today.salary_cap, minSalary); if (!why) setDeck((d) => [...d, c]); else setErr(t(`duel_why_${why}`)); };
  return (
    <section className="duel-daily" aria-label={t("duel_tab_daily")}>
      <p className="ax-note">{t("duel_daily_intro")}</p>
      {!isLoggedIn && <p className="ax-note">{t("duel_daily_guest")}</p>}
      {opp}
      <DeckBuilder seasons={[today.season]} season={today.season} onSeason={() => {}} pool={today.pool} loading={false} deck={deck} onAdd={add}
        onRemove={(c) => { setErr(""); setDeck((d) => d.filter((x) => x.id !== c.id)); }} onClear={() => { setDeck([]); setErr(""); }} cap={today.salary_cap}
        minSalary={minSalary} presets={[]} onPreset={() => {}} level="hard" onLevel={() => {}} strength={null} onStart={start} starting={busy} error={err}
        startLabel={today.started ? t("duel_daily_resume") : t("duel_daily_play")} hideLevel />
      {boardView}
    </section>
  );
}
