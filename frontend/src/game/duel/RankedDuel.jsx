import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { arcadeReq } from "../../lib/arcade";
import { saveSession } from "../../lib/rooms";
import { deckProblems, waitLabel, windowLabel } from "./duelModel";

const POLL_MS = 2000;
const errText = (e, fb) => (e?.message && !/^Request failed/.test(e.message) ? e.message : fb);

/** Dereceli sekme: giriş zorunlu. Deste seç → kuyruğa gir → bekleme (iptal edilebilir) → eşleşince oda oturumu kaydedilir ve `onMatched(code)` çağrılır.
 *  Puan/sıra ve sezon tablosu sunucudan; burada yalnız çizim + niyet. */
export default function RankedDuel({ deck, presets, cap, choice, onChoice, onEdit, onMatched }) {
  const { t } = useLang();
  const { isLoggedIn } = useAuth();
  const [me, setMe] = useState(null);
  const [board, setBoard] = useState(null);
  const [q, setQ] = useState(null);              // {status, waited, window}
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const done = useRef(false);

  const refresh = useCallback(async () => {
    try {
      const [m, b] = await Promise.all([arcadeReq("GET", "/duel/ranked/me"), arcadeReq("GET", "/duel/ranked/leaderboard", { params: { limit: 10 } })]);
      setMe(m); setBoard(b);
    } catch { /* kart görünümü isteğe bağlı */ }
  }, []);

  useEffect(() => { if (!isLoggedIn) return undefined; let live = true; arcadeReq("GET", "/duel/ranked/queue").then((s) => { if (live) setQ(s); }).catch(() => {}); queueMicrotask(refresh); return () => { live = false; }; }, [isLoggedIn, refresh]);

  const status = q?.status;
  useEffect(() => {                                   // kuyruktayken sunucuyu yokla; eşleşince odaya geç
    if (status !== "queued" && status !== "matched") return undefined;
    const go = (s) => { if (s.status === "matched" && !done.current) { done.current = true; saveSession(s.match.code, s.match.token, s.match.you); onMatched(s.match.code); } };
    if (status === "matched") { go(q); return undefined; }
    const id = setInterval(async () => {
      try { const s = await arcadeReq("GET", "/duel/ranked/queue"); setQ(s); go(s); } catch (e) { setErr(errText(e, t("duel_err_load"))); }
    }, POLL_MS);
    return () => clearInterval(id);
  }, [status]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!isLoggedIn) {
    return <section className="ax-result duel-ranked" aria-label={t("duel_tab_ranked")}><p className="ax-note">{t("duel_rk_login")} <Link to="/login">{t("duel_rk_login_link")}</Link></p></section>;
  }
  const opts = [...(deck.length ? [{ id: "mine", name: t("duel_my_deck"), cards: deck }] : []), ...presets.map((p) => ({ id: p.id, name: p.name, cards: p.cards }))];
  const pick = opts.find((o) => o.id === choice) || opts[0];
  const problems = pick ? deckProblems(pick.cards, cap) : ["none"];

  const join = async () => {
    setBusy(true); setErr("");
    try { setQ(await arcadeReq("POST", "/duel/ranked/queue", { body: { deck: pick.cards.map((c) => c.id) } })); }
    catch (e) { setErr(errText(e, t("duel_err_start"))); } finally { setBusy(false); }
  };
  const cancel = async () => {
    setBusy(true);
    try { await arcadeReq("DELETE", "/duel/ranked/queue"); setQ({ status: "idle" }); } catch (e) { setErr(errText(e, t("duel_err_move"))); } finally { setBusy(false); }
  };

  const searching = status === "queued";
  const found = status === "matched";
  return (
    <section className="ax-result duel-ranked" aria-label={t("duel_tab_ranked")}>
      {me && (
        <dl className="duel-rk-stats">
          <div><dt>{t("duel_rk_rating")}</dt><dd>{me.rating}</dd></div>
          <div><dt>{t("duel_rk_rank")}</dt><dd>{me.rank ? `#${me.rank}` : "—"}</dd></div>
          <div><dt>{t("duel_rk_season", { key: me.season_key })}</dt><dd>{t("duel_rk_record", { w: me.wins, l: me.games - me.wins })}</dd></div>
        </dl>
      )}
      {found ? <p className="ax-note" role="status">{t("duel_rk_found")}</p> : searching ? (
        <div className="duel-rk-queue" role="status" aria-live="polite">
          <p><b>{t("duel_rk_searching")}</b></p>
          <p className="ax-note">{t("duel_rk_waited", { time: waitLabel(q.waited) })} · {t("duel_rk_window", { range: windowLabel(q.window) })}</p>
          <button type="button" className="ax-btn ghost" disabled={busy} onClick={cancel}>{t("duel_rk_cancel")}</button>
        </div>
      ) : (
        <div className="duel-roomdeck" aria-label={t("duel_rk_deck")}>
          <p className="ax-eyebrow">{t("duel_rk_deck")}</p>
          {opts.length === 0 ? <p className="ax-note">{t("duel_no_deck")}</p> : (
            <div className="duel-roomdeck-pick">
              <select value={pick?.id} onChange={(e) => onChoice(e.target.value)} aria-label={t("duel_rk_deck")}>{opts.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
              <button type="button" className="ax-btn ghost" onClick={onEdit}>{t("duel_edit_deck_btn")}</button>
            </div>
          )}
          <div className="ax-actions"><button type="button" className="ax-btn" disabled={busy || problems.length > 0} onClick={join}>{t("duel_rk_find")}</button></div>
          <p className="ax-note">{t("duel_rk_note")}</p>
        </div>
      )}
      {err && <p className="ax-note" role="alert">{err}</p>}
      <div className="duel-rk-board">
        <p className="ax-eyebrow">{t("duel_rk_board")}</p>
        {!board || board.entries.length === 0 ? <p className="ax-note">{t("duel_rk_board_empty")}</p> : (
          <ol>{board.entries.map((e) => <li key={e.username}><span>#{e.rank}</span><b>{e.username}</b><i>{e.rating}</i></li>)}</ol>
        )}
      </div>
    </section>
  );
}
