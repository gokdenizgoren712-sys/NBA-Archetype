import { useCallback, useEffect, useMemo, useState } from "react";
import { SEO } from "../../hooks/useSEO";
import { useLang } from "../../contexts/LanguageContext";
import PlayerCard from "../../components/PlayerCard";
import { arcadeReq, shareText } from "../../lib/arcade";
import Leaderboard from "./Leaderboard";
import "./arcade.css";

const GAME = "cap-space";
const PICKS = 5;

/* Kalan bütçe / seçim durumu (saf — testlerde kaynak olarak doğrulanır). */
export function budgetState(cards, picked, budget) {
  const by = new Map(cards.map((c) => [c.id, c]));
  const spent = picked.reduce((s, id) => s + (by.get(id)?.salary || 0), 0);
  return { spent, left: budget - spent, over: spent > budget, full: picked.length === PICKS, ready: picked.length === PICKS && spent <= budget };
}

function Tile({ c, on, disabled, onToggle }) {
  const { t } = useLang();
  return (
    <button type="button" className={`cs-tile${on ? " on" : ""}`} aria-pressed={on} disabled={disabled && !on} onClick={() => onToggle(c.id)}
      aria-label={t("gm.cap.tile_aria", { name: c.name, pos: c.pos, arch: c.arch, salary: c.salary, off: c.off, dfn: c.dfn, chem: c.chem })}>
      <span className="cs-card"><PlayerCard size="xs" interactive={false} player={c.card} /></span>
      <span className="cs-price" aria-hidden="true">${c.salary}</span>
      <span className="cs-stats" aria-hidden="true">
        <span><b>{c.off}</b><i>{t("gm.cap.off")}</i></span>
        <span><b>{c.dfn}</b><i>{t("gm.cap.def")}</i></span>
        <span><b>{c.chem}</b><i>{t("gm.cap.chm")}</i></span>
      </span>
    </button>
  );
}

function Result({ r, day }) {
  const { t, tp, fmtNumber } = useLang();
  const [msg, setMsg] = useState("");
  const share = async () => { const s = await shareText(r.share); setMsg(s === "copied" ? t("gm.cap.copied") : s === "failed" ? t("gm.cap.share_fail") : ""); };
  const m = r.margin;
  return (
    <section className="ax-result cs-result" aria-live="polite">
      <p className="ax-eyebrow">{r.already_played ? t("gm.cap.already") : t("gm.cap.final")}</p>
      <p className="cs-score"><strong>{r.score}</strong><span>/100</span></p>
      <p className="cs-sub">{tp(m >= 0 ? "gm.cap.spent_beat" : "gm.cap.spent_lost", Math.abs(m) === 1 ? 1 : 2, { spent: r.spent, budget: r.budget, m: fmtNumber(Math.abs(m), { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })}</p>
      {r.rank && <p className="ax-note">{t("gm.cap.rank", { p: r.rank.place, n: r.rank.of })}</p>}
      <p className="ax-eyebrow cs-h">{t("gm.cap.your_five")}</p>
      <div className="cs-row">{r.picks.map((c) => <div key={c.id} className="cs-mini"><span className="cs-card"><PlayerCard size="xs" interactive={false} player={c.card} /></span><span className="cs-price">${c.salary}</span></div>)}</div>
      <p className="ax-eyebrow cs-h">{t("gm.cap.house_five")}</p>
      <div className="cs-row">{r.house.map((c) => <div key={c.id} className="cs-mini"><span className="cs-card"><PlayerCard size="xs" interactive={false} player={c.card} /></span></div>)}</div>
      <p className="ax-eyebrow cs-h">{t("gm.cap.others")}</p>
      <ul className="cs-strat">
        <li className="you"><span>{t("gm.cap.you")}</span><span className="cs-bar"><b style={{ width: `${r.score}%` }} /></span><em>{r.score}</em></li>
        {r.strategies.map((s) => <li key={s.key}><span>{s.label}</span><span className="cs-bar"><b style={{ width: `${s.score}%` }} /></span><em>{s.score}</em></li>)}
      </ul>
      <div className="ax-actions">
        <button type="button" className="ax-btn" onClick={share}>{t("gm.cap.share")}</button>
        {msg && <span className="ax-note" role="status">{msg}</span>}
      </div>
      <Leaderboard game={GAME} day={day} mode="daily" />
    </section>
  );
}

export default function CapSpace() {
  const { t: tr } = useLang();
  const [t, setT] = useState(null);
  const [err, setErr] = useState("");
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);

  const load = useCallback(async () => {
    try { setT(await arcadeReq("GET", "/capspace/today")); setErr(""); }
    catch (e) { setErr(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {                                   // tahta hesaplanırken (ilk istek, gün başı) kısa aralıkla yokla
    if (!t || t.ready) return undefined;
    const id = setTimeout(load, (t.retry_after || 4) * 1000);
    return () => clearTimeout(id);
  }, [t, load]);

  const cards = useMemo(() => (t?.bands || []).flatMap((b) => b.cards), [t]);
  const bs = budgetState(cards, picked, t?.budget || 0);
  const pct = t?.budget ? Math.min(100, (bs.spent / t.budget) * 100) : 0;
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < PICKS ? [...p, id] : p));
  const result = res || (t?.played ? t.result : null);

  const submit = async () => {
    setBusy(true); setErr("");
    try { setRes(await arcadeReq("POST", "/capspace/submit", { body: { ids: picked } })); }
    catch (e) { setErr(e.message); }
    setBusy(false);
  };

  return (
    <div className="ax cs">
      <SEO title={tr("gm.cap.seo_title")} description={tr("gm.cap.seo_desc")} path="/basketball/game/cap-space" />
      <div className="ax-head">
        <div>
          <p className="ax-eyebrow">{tr("gm.eyebrow.daily")}</p>
          <h1>{tr("gm.cap.h1")}</h1>
          <p className="ax-sub">{tr("gm.cap.sub")}</p>
        </div>
      </div>

      {err && <div className="ax-result" role="alert">{err}</div>}
      {t && !t.ready && <div className="ax-result" role="status"><p className="ax-eyebrow">{tr("gm.cap.todays_board")}</p><p className="dd-offer-text">{t.error ? tr("gm.cap.board_err") : tr("gm.cap.board_building")}</p></div>}

      {t?.ready && result && <Result r={result} day={t.day} />}

      {t?.ready && !result && (
        <>
          <div className="cs-budget" role="group" aria-label={tr("gm.cap.budget_aria")}>
            <div className="cs-budget-top">
              <span><strong>${bs.spent}</strong> {tr("gm.cap.spent_of", { budget: t.budget })}</span>
              <span className={bs.over ? "bad" : ""}>{bs.over ? tr("gm.cap.over_by", { n: -bs.left }) : tr("gm.cap.left", { n: bs.left })}</span>
              <span>{tr("gm.cap.picked", { n: picked.length, max: PICKS })}</span>
            </div>
            <div className={`cs-meter${bs.over ? " over" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={t.budget} aria-valuenow={bs.spent}><b style={{ width: `${pct}%` }} /></div>
          </div>

          {t.bands.map((b) => {
            const sal = b.cards.map((c) => c.salary);
            return (
              <section key={b.key} className="cs-band" aria-label={tr("gm.cap.tier_aria", { band: tr(`gm.cap.band.${b.key}`) })}>
                <h2 className="ax-eyebrow">{tr(`gm.cap.band.${b.key}`)} · ${Math.min(...sal)}–${Math.max(...sal)}</h2>
                <div className="cs-grid">
                  {b.cards.map((c) => <Tile key={c.id} c={c} on={picked.includes(c.id)} disabled={picked.length >= PICKS} onToggle={toggle} />)}
                </div>
              </section>
            );
          })}

          <div className="cs-dock">
            <span className={bs.over ? "bad" : ""}>{picked.length < PICKS ? tr("gm.cap.pick_more", { n: PICKS - picked.length }) : bs.over ? tr("gm.cap.over_budget", { n: -bs.left }) : tr("gm.cap.ready", { n: bs.left })}</span>
            <button type="button" className="ax-btn" disabled={!bs.ready || busy} onClick={submit}>{busy ? tr("gm.cap.playing") : tr("gm.cap.lock")}</button>
          </div>
        </>
      )}
    </div>
  );
}
