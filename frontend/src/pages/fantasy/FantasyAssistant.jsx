// Tasarım 8 — Canlı draft asistanı. Gerçek bir draft başka bir yerde oynanırken
// her pick "Taken" ya da "Mine" diye işaretlenir; öneri kadrona göre yeniden
// hesaplanır. Kayıt tarayıcıda (lig başına) + istenirse hesaba.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import PaIcon from "../../components/shell/PaIcon";
import { ARCHETYPE_COLOR } from "../../constants/archetypeColors";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { rich } from "../../i18n/rich";
import { SEO } from "../../hooks/useSEO";
import { fz } from "./fantasyApi";
import { ErrorNote, Meter, ProbBar, ProjectionTag, ValidationNotice, fmt1, pct } from "./ui";
import { pickOwner, useAsync, useFantasy, useIsPhone } from "./useFantasy";

const fold = (s) => (s || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();
const key = (f) => `fz_assist_${JSON.stringify([f.apiFormat, f.t, f.s])}`;
function load(f) { try { return JSON.parse(localStorage.getItem(key(f)) || "[]"); } catch { return []; } }
function save(f, order) { try { localStorage.setItem(key(f), JSON.stringify(order)); } catch { /* özel mod */ } }

export default function FantasyAssistant() {
  const f = useFantasy();
  const { t, tp } = useLang();
  const phone = useIsPhone();
  const { isLoggedIn } = useAuth();
  const [order, setOrder] = useState(() => load(f));
  const [undo, setUndo] = useState(null);
  const [q, setQ] = useState("");
  const [punt, setPunt] = useState([]);
  const [dismissed, setDismissed] = useState([]);
  const [rec, setRec] = useState(null);
  const [recErr, setRecErr] = useState(null);
  const [savedId, setSavedId] = useState(null);
  const [saveErr, setSaveErr] = useState("");
  const input = useRef(null);
  const seq = useRef(0);

  useEffect(() => { setOrder(load(f)); setPunt([]); setDismissed([]); }, [f.apiFormat, f.t, f.s]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { save(f, order); }, [order]);   // eslint-disable-line react-hooks/exhaustive-deps

  const pool = useAsync(() => fz.rankings(f.apiFormat, f.apiTeams, { limit: 300, source: f.projection }), JSON.stringify([f.apiFormat, f.apiTeams, f.projection]));
  const byId = useMemo(() => Object.fromEntries((pool.data?.players || []).map((p) => [p.player_id, p])), [pool.data]);

  const taken = order.filter((o) => !o.mine).map((o) => o.id);
  const mine = order.filter((o) => o.mine).map((o) => o.id);
  const current = order.length + 1;
  const done = current > f.t * f.rosterSize || mine.length >= f.rosterSize;

  useEffect(() => {
    if (done) { setRec(null); return; }
    const my = ++seq.current;
    setRecErr(null);
    fz.recommend({ format: f.apiFormat, teams: f.apiTeams, slot: f.s, taken, mine, punt, current_pick: current, n: 15, projection: f.projection })
      .then((d) => my === seq.current && setRec(d))
      .catch((e) => my === seq.current && setRecErr(e));
  }, [order, punt, f.apiFormat, f.apiTeams, f.s, f.projection]);   // eslint-disable-line react-hooks/exhaustive-deps

  const mark = useCallback((p, isMine) => {
    setOrder((o) => (o.some((x) => x.id === p.player_id) ? o : [...o, { id: p.player_id, mine: isMine }]));
    setUndo({ name: p.name, mine: isMine });
    setQ("");
    input.current?.focus();
  }, []);
  const undoLast = useCallback(() => {
    setOrder((o) => o.slice(0, -1));
    setUndo(null);
  }, []);

  // Liste: arama boşsa öneriler (uyuma göre), doluysa işaretlenmemiş herkes (isimle).
  const marked = new Set(order.map((o) => o.id));
  const qq = fold(q.trim());
  const list = qq
    ? (pool.data?.players || []).filter((p) => !marked.has(p.player_id) && fold(p.name).includes(qq)).slice(0, 12)
        .map((p) => ({ p, v: p.value, avail: null, why: "" }))
    : (rec?.recommendations || []).map((r) => ({
        p: r.player, v: r.player.value, avail: r.available_next_pick,
        why: r.boosts?.length ? t("fz.as.helps", { list: r.boosts.join(" · ") }) : "",
      }));

  useEffect(() => {
    const h = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && order.length) { e.preventDefault(); undoLast(); return; }
      if (e.key === "Enter" && document.activeElement === input.current && list[0]) {
        e.preventDefault();
        mark(list[0].p, e.shiftKey);
      }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [list, order.length, mark, undoLast]);

  const nextMine = rec?.current_pick;
  const onClock = !done && pickOwner(current, f.t) === f.s;
  const round = Math.ceil(current / f.t);
  const pickLabel = done ? t("fz.as.complete") : t("fz.as.round_pick", { r: round, p: current });
  const status = done ? t("fz.as.all_set") : onClock ? t("fz.as.on_clock") : tp("fz.as.until", nextMine - current);
  const undoText = undo ? t(undo.mine ? "fz.as.marked_mine" : "fz.as.marked_taken", { name: undo.name }) : "";
  const suggestion = (rec?.punt_suggestion || []).filter((c) => !dismissed.includes(c) && !punt.includes(c));
  const probs = rec?.category_prob ? Object.entries(rec.category_prob) : [];
  const log = [...order].slice(-6).reverse();
  const nameOf = (id) => byId[id]?.name || `#${id}`;

  const saveToAccount = async () => {
    const body = { kind: "assistant", name: t("fz.as.save_name", { fmt: f.fmtInfo.short, s: f.s }), format: f.apiFormat, teams: f.t, slot: f.s, state: { order } };
    setSaveErr("");
    try {
      const d = savedId ? await fz.drafts.update(savedId, { state: { order } }) : await fz.drafts.create(body);
      setSavedId(d.id);
    } catch (e) {
      setSaveErr(e.message);
    }
  };
  const startOver = () => { if (window.confirm(t("fz.as.confirm_clear"))) { setOrder([]); setUndo(null); setSavedId(null); } };

  const row = ({ p, v, avail, why }) => (
    <div key={p.player_id} className="fz-row"
      style={phone
        ? { display: "flex", alignItems: "center", gap: 8, minHeight: 68 }
        : { display: "grid", gridTemplateColumns: "minmax(0,1fr) 52px 110px 180px", gap: 10, alignItems: "center", minHeight: 60 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0, flex: 1 }}>
        <span style={{ fontSize: 15, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{p.name}</span>
        <span className="fz-meta" style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
          {phone
            ? <>{p.eligible.join(",") || "Util"} · {fmt1(v)}{avail != null && <> · {t("fz.as.at_pick", { n: nextMine })} <span style={{ color: avail >= 0.65 ? "var(--good)" : avail < 0.35 ? "var(--danger)" : "var(--text-primary)" }}>{pct(avail)}</span></>}</>
            : <>{p.team} · {p.eligible.join(",") || "Util"} · <span style={{ color: ARCHETYPE_COLOR[p.archetype] || "var(--text-muted)" }}>{p.archetype || "—"}</span>{why ? ` · ${why}` : ""}</>}
        </span>
      </div>
      {!phone && <span className="fz-num" style={{ fontSize: 17, textAlign: "right" }}>{fmt1(v)}</span>}
      {!phone && (avail != null ? <Meter p={avail} width={44} /> : <span className="fz-meta" style={{ textAlign: "right" }}>–</span>)}
      <div style={{ display: "flex", gap: 6, justifyContent: "flex-end" }}>
        <button className="fz-btn" style={phone ? { width: 72, height: 48 } : { height: 40, padding: "0 14px" }} onClick={() => mark(p, false)}>{t("fz.as.taken")}</button>
        <button className="fz-btn light" style={phone ? { width: 64, height: 48 } : { height: 40, padding: "0 14px" }} onClick={() => mark(p, true)}>{t("fz.as.mine")}</button>
      </div>
    </div>
  );

  const search = (
    <label className="fz-search primary">
      <PaIcon name="search" size={20} style={{ color: "var(--text-primary)" }} />
      <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} autoFocus={!phone}
        placeholder={phone ? t("fz.as.ph_phone") : t("fz.as.ph_desk")} aria-label={t("fz.as.search_aria")} />
    </label>
  );

  const puntCard = suggestion.length > 0 && f.kind === "categories" && (
    <div className="fz-card" style={{ padding: phone ? "10px 12px" : 18, display: "flex", flexDirection: phone ? "row" : "column", alignItems: phone ? "center" : "stretch", gap: 10 }}>
      {phone
        ? <span style={{ flex: 1, fontSize: 13, lineHeight: 1.4 }}>{rich(t("fz.as.punt_phone"), { c: <b style={{ fontWeight: 600 }}>{suggestion[0]}</b> })}</span>
        : <>
            <span style={{ fontSize: 14, fontWeight: 600 }}>{t("fz.as.punt_t", { c: suggestion[0] })}</span>
            <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.5 }}>
              {t("fz.as.punt_d", { c: suggestion[0], p: pct(rec.category_prob[suggestion[0]]) })}
            </span>
          </>}
      <div style={{ display: "flex", gap: 8 }}>
        <button className="fz-btn sm" onClick={() => setPunt((p) => [...p, suggestion[0]])}>{phone ? t("fz.as.apply") : t("fz.as.apply_punt")}</button>
        {!phone && <button className="fz-btn sm quiet fz-muted" onClick={() => setDismissed((d) => [...d, suggestion[0]])}>{t("fz.as.dismiss")}</button>}
      </div>
    </div>
  );

  const listBody = (
    <div style={{ display: "flex", flexDirection: "column" }}>
      {!phone && (
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) 52px 110px 180px", gap: 10, height: 32, alignItems: "center", boxShadow: "inset 0 -1px 0 var(--line)", fontSize: 12, color: "var(--text-muted)" }}>
          <span>{qq ? t("fz.as.h.matching") : t("fz.as.h.available")}</span><span style={{ textAlign: "right" }}>{t("fz.as.h.value")}</span>
          <span style={{ textAlign: "right" }}>{nextMine ? t("fz.as.h.still", { n: nextMine }) : ""}</span><span />
        </div>
      )}
      {recErr && !qq && <ErrorNote error={recErr} what={t("fz.as.what")} />}
      {!qq && <ProjectionTag />}
      {!qq && <ValidationNotice v={rec?.validation} compact />}
      {list.map(row)}
      {list.length === 0 && !recErr && (
        <span className="fz-sub" style={{ padding: "24px 0" }}>{done ? t("fz.as.complete_d") : qq ? t("fz.as.no_match") : t("fz.as.loading")}</span>
      )}
    </div>
  );

  return (
    <>
      <SEO title={t("fz.as.seo_title")} description={t("fz.as.seo_desc")} path="/basketball/fantasy/assistant" />
      {!phone ? (
        <div className="fz-page" style={{ display: "grid", gridTemplateColumns: "240px minmax(0,1fr) 320px", gap: 32, maxWidth: 1400, paddingTop: 24 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span className="fz-meta">{pickLabel}</span>
              <span className="fz-d" style={{ fontSize: 28, lineHeight: 1.1, color: onClock ? "var(--accent)" : "var(--text-primary)" }}>{status}</span>
              {!done && nextMine && <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.as.next_pick", { n: nextMine })}</span>}
            </div>
            <div style={{ display: "flex", flexDirection: "column" }}>
              <span style={{ fontSize: 13, fontWeight: 600, paddingBottom: 6 }}>{t("fz.as.recent")}</span>
              {log.map((o, i) => (
                <div key={o.id} className="fz-row" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 36, fontSize: 13 }}>
                  <span><span className="fz-muted" style={{ marginRight: 8 }}>{order.length - i}</span>{nameOf(o.id)}</span>
                  <span style={{ fontSize: 12, color: o.mine ? "var(--text-primary)" : "var(--text-muted)" }}>{o.mine ? t("fz.as.mine") : t("fz.as.taken")}</span>
                </div>
              ))}
              {!log.length && <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.as.nothing")}</span>}
            </div>
            <button className="fz-btn" disabled={!order.length} onClick={undoLast}>{t("fz.as.undo_last")}</button>
            <span className="fz-meta" style={{ lineHeight: 1.5 }}>{t("fz.as.keys")}</span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {isLoggedIn && <button className="fz-btn sm" disabled={!order.length} onClick={saveToAccount}>{savedId ? t("fz.as.save_again") : t("fz.as.save_acc")}</button>}
              <button className="fz-btn sm quiet fz-muted" disabled={!order.length} onClick={startOver}>{t("fz.as.start_over")}</button>
            </div>
            {saveErr && <span className="fz-err">{saveErr}</span>}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
            {search}
            {undo && (
              <div className="fz-notice" style={{ height: 44 }}>
                <span style={{ flex: 1, fontSize: 14 }}>{undoText}</span>
                <button className="fz-link" style={{ fontSize: 14, fontWeight: 600 }} onClick={undoLast}>{t("fz.as.undo")}</button>
              </div>
            )}
            {listBody}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
            {puntCard}
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingBottom: 4 }}>
                <span className="fz-h2">{t("fz.as.your_team")}</span><span className="fz-meta">{t("fz.as.n_of", { a: mine.length, b: f.rosterSize })}</span>
              </div>
              {mine.map((id) => (
                <div key={id} className="fz-row" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 36 }}>
                  <span style={{ fontSize: 14 }}>{nameOf(id)}</span><span className="fz-meta">{byId[id]?.eligible?.join(",") || ""}</span>
                </div>
              ))}
              {!mine.length && <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.as.mark_hint")}</span>}
            </div>
            {probs.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <span className="fz-h2" style={{ paddingBottom: 4 }}>{t("fz.as.cat_profile")}</span>
                {probs.map(([c, p]) => <ProbBar key={c} cat={c} p={p} sm dim={punt.includes(c)} />)}
                {punt.length > 0 && <button className="fz-link" style={{ alignSelf: "flex-start", fontSize: 12 }} onClick={() => setPunt([])}>{t("fz.as.clear_punt", { list: punt.join(", ") })}</button>}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", minHeight: "calc(100% - 52px)" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "12px 16px", boxShadow: "inset 0 -1px 0 var(--raised)" }}>
            <div style={{ display: "flex", flexDirection: "column" }}>
              <span className="fz-meta">{pickLabel}{nextMine && !done ? t("fz.as.next_phone", { n: nextMine }) : ""}</span>
              <span className="fz-d" style={{ fontSize: 22, lineHeight: 1.1, color: onClock ? "var(--accent)" : "var(--text-primary)" }}>{status}</span>
            </div>
            <button className="fz-btn" disabled={!order.length} onClick={undoLast}>{t("fz.as.undo")}</button>
          </div>
          <div style={{ flex: 1, padding: "4px 16px 0", display: "flex", flexDirection: "column", gap: 8 }}>
            {puntCard}
            {listBody}
          </div>
          {undo && (
            <div className="fz-notice" style={{ margin: "0 16px 8px", height: 48, borderRadius: "var(--radius-frame)", boxShadow: "none" }}>
              <span style={{ flex: 1, fontSize: 14, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{undoText}</span>
              <button className="fz-link" style={{ fontSize: 14, fontWeight: 600 }} onClick={undoLast}>{t("fz.as.undo")}</button>
            </div>
          )}
          <div style={{ position: "sticky", bottom: 0, padding: "10px 16px 20px", background: "var(--bg-base)", boxShadow: "inset 0 1px 0 var(--raised)" }}>{search}</div>
        </div>
      )}
    </>
  );
}
