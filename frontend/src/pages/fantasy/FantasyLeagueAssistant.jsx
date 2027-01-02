// Fantasy Assistant — kullanıcının GERÇEK ligi: ekran görüntüsü → taslak kadro → onay → sohbet.
// Hesap sunucuda deterministik; model yalnız seçer ve gerekçe yazar (api/fantasy_assistant.py).
import PaIcon from "../../components/shell/PaIcon";
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { SEO } from "../../hooks/useSEO";
import {
  suggestions, assistantNext, draftToPayload, fa, inviteUrl, isComingSoon, joinCodeFromSearch, nearLimit, quotaText, savePendingJoin,
  connectFromSearch, importSummary, savePendingConnect, startYahooConnect, syncedText, takePendingConnect, takePendingJoin, trimHistory, unmatchedCount, updatedText, validateImage, yahooReturn,
} from "../../lib/fantasyAssistant";
import { LineIcon, SignInPrompt } from "./ui";

const PLATFORMS = [["espn", "ESPN"], ["yahoo", "Yahoo"], ["sleeper", "Sleeper"], ["other", "fz.la.platform.other"]];
const SCORING = [["9-cat", "9-cat"], ["8-cat", "8-cat"], ["roto", "Roto"], ["points", "fz.la.scoring.points"]];

function Notice({ children, tone }) {
  return <div className="fz-state" role={tone === "err" ? "alert" : "status"}><span className={`b ${tone || ""}`}>{children}</span></div>;
}

function ComingSoon() {
  const { t } = useLang();
  return (
    <div className="fz-card" style={{ textAlign: "center", padding: "36px 22px" }}>
      <h2 style={{ margin: 0 }}>{t("fz.la.soon.title")}</h2>
      <p className="fz-sub" style={{ maxWidth: 460, margin: "10px auto 0" }}>
        {t("fz.la.soon.body")}
      </p>
    </div>
  );
}

function NewLeague({ onCreated }) {
  const { t } = useLang();
  const [name, setName] = useState("");
  const [platform, setPlatform] = useState("espn");
  const [scoring, setScoring] = useState("9-cat");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true); setErr("");
    try { onCreated(await fa.createLeague({ name: name.trim(), platform, scoring })); setName(""); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="fz-card" style={{ display: "grid", gap: 10 }}>
      <strong>{t("fz.la.add_league")}</strong>
      <input className="fz-input" aria-label={t("fz.la.league_name")} placeholder={t("fz.la.league_name")} maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <select className="fz-input" aria-label={t("fz.la.platform")} value={platform} onChange={(e) => setPlatform(e.target.value)}>
          {PLATFORMS.map(([v, l]) => <option key={v} value={v}>{l.startsWith("fz.") ? t(l) : l}</option>)}
        </select>
        <select className="fz-input" aria-label={t("fz.la.scoring")} value={scoring} onChange={(e) => setScoring(e.target.value)}>
          {SCORING.map(([v, l]) => <option key={v} value={v}>{l.startsWith("fz.") ? t(l) : l}</option>)}
        </select>
        <button className="fz-btn light" disabled={busy || !name.trim()}>{busy ? t("fz.la.creating") : t("fz.la.create")}</button>
      </div>
      {err && <Notice tone="err">{err}</Notice>}
    </form>
  );
}

/** Taslak kadro tablosu: isimleri düzelt, satır sil, "benim takımım" işaretle, onayla. */
function DraftEditor({ leagueId, draft, onSaved, onDiscard }) {
  const { t, tp } = useLang();
  const [name, setName] = useState(draft.team_name || "");
  const [mine, setMine] = useState(!!draft.is_mine);
  const [rows, setRows] = useState(() => draft.players.map((p) => ({ ...p, edited: false })));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const edit = (i, v) => setRows((r) => r.map((x, j) => (j === i ? { ...x, raw_name: v, edited: true, matched_name: null } : x)));
  const save = async () => {
    setBusy(true); setErr("");
    try { onSaved(await fa.saveTeam(leagueId, draftToPayload({ teamId: draft.team_id, name, isMine: mine, players: rows }))); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };
  const missing = unmatchedCount(rows.filter((r) => !r.edited));
  return (
    <div className="fz-card" style={{ display: "grid", gap: 10 }}>
      <strong>{draft.team_id ? t("fz.la.edit_roster") : t("fz.la.review_roster")}</strong>
      <span className="fz-sub" style={{ fontSize: 13 }}>
        {t("fz.la.check_names")}
        {missing > 0 && tp("fz.la.unmatched", missing)}
      </span>
      <input className="fz-input" aria-label={t("fz.la.team_name")} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
      <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 14 }}>
        <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> {t("fz.la.this_is_mine")}
      </label>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
        <thead><tr style={{ textAlign: "left" }}><th>{t("fz.la.col.screen")}</th><th>{t("fz.la.col.matched")}</th><th /></tr></thead>
        <tbody>
          {rows.map((p, i) => (
            <tr key={i}>
              <td><input className="fz-input" aria-label={t("fz.la.player_n", { n: i + 1 })} value={p.raw_name} onChange={(e) => edit(i, e.target.value)} /></td>
              <td>{p.edited ? <span className="fz-sub">{t("fz.la.will_rematch")}</span> : p.player_id != null ? p.matched_name : <span style={{ color: "var(--fz-bad, var(--danger))" }}>{t("fz.la.no_match")}</span>}</td>
              <td><button className="fz-btn quiet sm" aria-label={t("fz.la.remove_name", { name: p.raw_name })} onClick={() => setRows((r) => r.filter((_, j) => j !== i))}><PaIcon name="close" size={16} /></button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <button className="fz-btn quiet sm" style={{ justifySelf: "start" }} onClick={() => setRows((r) => [...r, { raw_name: "", player_id: null, edited: true }])}>{t("fz.la.add_player")}</button>
      {err && <Notice tone="err">{err}</Notice>}
      <div style={{ display: "flex", gap: 8 }}>
        <button className="fz-btn light" disabled={busy || !name.trim() || !rows.some((r) => r.raw_name.trim())} onClick={save}>{busy ? t("fz.la.saving") : t("fz.la.confirm")}</button>
        <button className="fz-btn quiet" onClick={onDiscard}>{t("fz.la.discard")}</button>
      </div>
    </div>
  );
}

function Upload({ leagueId, onDraft, onQuota, disabled }) {
  const { t } = useLang();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const input = useRef(null);
  const pick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    const bad = validateImage(file, t);
    if (bad) { setErr(bad); return; }
    setBusy(true); setErr("");
    try { const d = await fa.screenshot(leagueId, file); onQuota(d.user_quota_left); onDraft(d); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <div className="fz-card" style={{ display: "grid", gap: 8 }}>
      <strong>{t("fz.la.up.title")}</strong>
      <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.la.up.body")}</span>
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden onChange={pick} />
      <button className="fz-btn" style={{ justifySelf: "start" }} disabled={busy || disabled} onClick={() => input.current?.click()}>{busy ? t("fz.la.up.reading") : t("fz.la.up.btn")}</button>
      {err && <Notice tone="err">{err}</Notice>}
    </div>
  );
}

function Chat({ leagueId, ready, onQuota, onClose }) {
  const { t, lang } = useLang();
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "nearest" }); }, [msgs, busy]);
  useEffect(() => setMsgs([]), [leagueId]);
  const send = useCallback(async (q) => {
    const message = q.trim();
    if (!message || busy || leagueId == null) return;
    const history = trimHistory(msgs);
    setMsgs((m) => [...m, { role: "user", content: message }]); setText(""); setBusy(true);
    try {
      const r = await fa.chat({ league_id: leagueId, message, history, lang });   // lang: asistan cevap dili (sunucu tarafı okur; yoksa yok sayar)
      onQuota(r.user_quota_left);
      setMsgs((m) => [...m, { role: "assistant", content: r.answer }]);
    } catch (x) {
      setMsgs((m) => [...m, { role: "assistant", content: x.message, error: true }]);
    } finally { setBusy(false); }
  }, [busy, msgs, leagueId, onQuota, lang]);
  return (
    <section className="fa-chat" aria-label={t("fz.la.chat")}>
      <header className="fa-chat-head">
        <strong style={{ flex: 1 }}>{t("fz.la.ask_head")}</strong>
        {onClose && <button className="fa-chat-close" aria-label={t("fz.la.close_chat")} onClick={onClose}><PaIcon name="close" size={20} /></button>}
      </header>
      <div className="fa-chat-msgs" aria-live="polite">
        {!ready && <span className="fz-sub" style={{ fontSize: 13 }}>
          {leagueId == null ? t("fz.la.chat_need_league") : t("fz.la.chat_need_team")}</span>}
        {msgs.map((m, i) => (
          <div key={i} className={`fa-msg ${m.role}${m.error ? " err" : ""}`}>{m.content}</div>
        ))}
        {busy && <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.la.thinking")}</span>}
        <div ref={end} />
      </div>
      {ready && msgs.length === 0 && (
        <div className="fa-chat-sugg">
          {suggestions(t).map((q) => <button key={q} className="fz-btn quiet sm" onClick={() => send(q)}>{q}</button>)}
        </div>
      )}
      <form className="fa-chat-form" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <input className="fz-input" style={{ flex: 1, minWidth: 0 }} aria-label={t("fz.la.message")} placeholder={t("fz.la.placeholder")} maxLength={1000}
          value={text} disabled={!ready} onChange={(e) => setText(e.target.value)} />
        <button className="fz-btn light" disabled={!ready || busy || !text.trim()}>{t("fz.la.send")}</button>
      </form>
    </section>
  );
}

/** Mobil klavye: görünür alan yüksekliği (visualViewport) — sheet giriş kutusunu klavyenin üstünde tutar. */
function useVisualHeight(active) {
  const [h, setH] = useState(null);
  useEffect(() => {
    const vv = window.visualViewport;
    if (!active || !vv) return undefined;
    const upd = () => setH(Math.round(vv.height));
    upd();
    vv.addEventListener("resize", upd);
    return () => vv.removeEventListener("resize", upd);
  }, [active]);
  return active ? h : null;
}

/** Girişsiz kullanıcı: bekleyen davet kodu varsa giriş sonrası aynı kodla geri döner (next güvenli yol, bkz. lib/safeNext). */
function SignIn() {
  const { t } = useLang();
  const pending = takePendingJoin();
  const wantsYahoo = takePendingConnect();
  return <SignInPrompt next={assistantNext(pending, wantsYahoo)}
    text={pending ? t("fz.la.si.join") : wantsYahoo ? t("fz.la.si.yahoo") : t("fz.la.si.default")} />;
}

/** Yahoo Fantasy bağlantısı (OAuth, salt okunur): sitenin giriş yöntemi değil, lig kaynağı. Ekran görüntüsü yolu yedek olarak kalır. */
function YahooPanel({ league, onImported }) {
  const { t, tp, lang } = useLang();
  const [st, setSt] = useState(null);                 // {configured, connected, leagues}
  const [yl, setYl] = useState(null);                 // Yahoo'daki NBA ligleri
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(() => yahooReturn(window.location.search, t));
  const [lines, setLines] = useState([]);
  useEffect(() => {
    if (msg) window.history.replaceState(null, "", window.location.pathname);          // ?yahoo=… adreste kalmasın
    fa.yahooStatus().then(setSt).catch(() => setSt({ configured: false }));
  }, []);                                                                                // eslint-disable-line react-hooks/exhaustive-deps
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!st?.connected) return;
    fa.yahooLeagues().then((r) => { setYl(r.leagues); setKey((k) => k || r.leagues.find((l) => !l.linked_league_id)?.league_key || r.leagues[0]?.league_key || ""); })
      .catch((x) => setMsg({ kind: "err", message: x.message }));
  }, [st?.connected, tries]);
  if (!st?.configured) return null;                // anahtarlar yoksa özellik gizli
  const run = async (what, fn) => {
    setBusy(what); setMsg(null); setLines([]);
    try { await fn(); } catch (x) { setMsg({ kind: "err", message: x.message }); } finally { setBusy(""); }
  };
  const connect = () => run("connect", async () => { window.location.href = (await fa.yahooConnect(lang)).url; });
  const doImport = () => run("import", async () => {
    const r = await fa.yahooImport(key);
    setLines(importSummary(r, t, tp)); setMsg({ kind: "ok", message: t("fz.la.y.imported") });
    setSt(await fa.yahooStatus()); onImported(r.league_id);
  });
  const sync = () => run("sync", async () => {
    const r = await fa.yahooSync(league.id, true);
    setLines(importSummary(r, t, tp)); setMsg({ kind: "ok", message: t("fz.la.y.synced") });
    setSt(await fa.yahooStatus()); onImported(league.id);
  });
  const disconnect = () => run("disconnect", async () => {
    if (!window.confirm(t("fz.la.y.confirm_disc"))) return;
    await fa.yahooDisconnect();
    setSt(await fa.yahooStatus()); setYl(null); setMsg({ kind: "ok", message: t("fz.la.y.disconnected") });
  });
  const linked = league?.yahoo;
  const mine = linked && st.leagues?.some((l) => l.id === league.id);       // yalnız bağlayan kişi senkronlayabilir
  return (
    <div className="fz-card" style={{ display: "grid", gap: 8 }}>
      <strong>{t("fz.la.y.title")}</strong>
      {!st.connected ? (
        <>
          <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.la.y.pitch")}</span>
          <button className="fz-btn light" style={{ justifySelf: "start", minHeight: 44 }} disabled={!!busy} onClick={connect}>{busy === "connect" ? t("fz.la.y.opening") : t("fz.la.y.connect")}</button>
        </>
      ) : (
        <>
          <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.la.y.is_connected")}{yl && yl.length === 0 ? t("fz.la.y.none_found") : ""}</span>
          {yl === null && msg?.kind === "err" && (
            <button className="fz-btn quiet sm" style={{ justifySelf: "start", minHeight: 44 }} onClick={() => { setMsg(null); setTries((n) => n + 1); }}>{t("fz.la.y.retry")}</button>
          )}
          {yl?.length > 0 && (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <select className="fz-input" aria-label={t("fz.la.y.league")} value={key} onChange={(e) => setKey(e.target.value)} style={{ minHeight: 44 }}>
                {yl.map((l) => <option key={l.league_key} value={l.league_key}>{t(l.linked_league_id ? "fz.la.y.opt_imported" : "fz.la.y.opt", { name: l.name, n: l.num_teams })}</option>)}
              </select>
              <button className="fz-btn light" style={{ minHeight: 44 }} disabled={!!busy || !key} onClick={doImport}>{busy === "import" ? t("fz.la.y.importing") : t("fz.la.y.import")}</button>
            </div>
          )}
          {linked && (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <span className="fz-sub" style={{ fontSize: 13 }}>{league.name}: {syncedText(linked.synced_at, Date.now(), t, tp)}</span>
              {mine && <button className="fz-btn quiet sm" style={{ minHeight: 44 }} disabled={!!busy} onClick={sync}>{busy === "sync" ? t("fz.la.y.syncing") : t("fz.la.y.sync")}</button>}
            </div>
          )}
          <button className="fz-btn quiet sm danger" style={{ justifySelf: "start", minHeight: 44 }} disabled={!!busy} onClick={disconnect}>{t("fz.la.y.disconnect")}</button>
        </>
      )}
      {msg && <Notice tone={msg.kind === "err" ? "err" : undefined}>{msg.message}</Notice>}
      {lines.map((l, i) => <span key={i} className="fz-sub" style={{ fontSize: 13 }}>{l}</span>)}
      <span className="fz-sub" style={{ fontSize: 12 }}>{t("fz.la.y.prefer")}</span>
    </div>
  );
}

function Roster({ team, isOwner, onEdit, onDelete, onClaim }) {
  const { t, tp } = useLang();
  const info = updatedText(team, Date.now(), t, tp);
  const taken = team.claimed_by && !team.is_mine;
  return (
    <div className="fz-card" style={{ display: "grid", gap: 6 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <strong style={{ flex: 1 }}>{team.name}{team.is_mine ? t("fz.la.r.yours") : taken ? ` · ${team.claimed_by}` : ""}</strong>
        {team.is_mine
          ? <button className="fz-btn quiet sm" onClick={() => onClaim(null)}>{t("fz.la.r.not_mine")}</button>
          : !taken && <button className="fz-btn quiet sm" onClick={() => onClaim(team.id)}>{t("fz.la.this_is_mine")}</button>}
        <button className="fz-btn quiet sm" onClick={() => onEdit(team)}>{t("fz.la.r.edit")}</button>
        {isOwner && <button className="fz-btn quiet sm danger" onClick={() => onDelete(team)}>{t("fz.la.r.remove")}</button>}
      </div>
      <span className="fz-sub" style={{ fontSize: 13 }}>{team.players.map((p) => p.raw_name).join(" · ") || t("fz.la.r.empty")}</span>
      {info && <span className="fz-sub" style={{ fontSize: 12 }}>{info}</span>}
    </div>
  );
}

/** Sahip: davet linki (kopyala / yenile / iptal). Herkes: üye listesi. */
function Members({ league, members, onLeague }) {
  const { t } = useLang();
  const [msg, setMsg] = useState("");
  const code = league.invite_code;
  const url = inviteUrl(window.location.origin, code);
  const act = async (fn, ok) => {
    try { const r = await fn(); onLeague({ invite_code: r.invite_code }); setMsg(ok); } catch (x) { setMsg(x.message); }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setMsg(t("fz.la.m.copied")); } catch { setMsg(url); }
  };
  return (
    <div className="fz-card" style={{ display: "grid", gap: 8 }}>
      <strong>{t("fz.la.m.title")}</strong>
      <span className="fz-sub" style={{ fontSize: 13 }}>
        {members.map((m) => `${m.username}${m.role === "owner" ? t("fz.la.m.owner") : ""}`).join(" · ")}
      </span>
      {league.role === "owner" && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {code
            ? <>
                <button className="fz-btn light sm" onClick={copy}>{t("fz.la.m.copy")}</button>
                <button className="fz-btn quiet sm" onClick={() => act(() => fa.rotateInvite(league.id), t("fz.la.m.new_done"))}>{t("fz.la.m.new_link")}</button>
                <button className="fz-btn quiet sm danger" onClick={() => act(() => fa.revokeInvite(league.id), t("fz.la.m.off_done"))}>{t("fz.la.m.off")}</button>
              </>
            : <button className="fz-btn light sm" onClick={() => act(() => fa.rotateInvite(league.id), t("fz.la.m.created"))}>{t("fz.la.m.create")}</button>}
        </div>
      )}
      <span className="fz-sub" style={{ fontSize: 12 }}>{t("fz.la.m.shared")}</span>
      {msg && <span className="fz-sub" role="status" style={{ fontSize: 13, wordBreak: "break-all" }}>{msg}</span>}
    </div>
  );
}

export default function FantasyLeagueAssistant() {
  const { t, tp, lang } = useLang();
  const { isLoggedIn } = useAuth();
  const [status, setStatus] = useState(null);
  const [leagues, setLeagues] = useState([]);
  const [sel, setSel] = useState(null);
  const [teams, setTeams] = useState([]);
  const [info, setInfo] = useState(null);       // {league (role, invite_code, my_team_id), members}
  const [draft, setDraft] = useState(null);
  const [err, setErr] = useState("");

  const setQuota = useCallback((q) => q && setStatus((s) => (s ? { ...s, user_quota_left: q } : s)), []);
  useEffect(() => { fa.status().then(setStatus).catch((x) => setErr(x.message)); }, [isLoggedIn]);
  // Davet linki (?join=KOD): kodu sakla (girişsiz kullanıcı giriş yapıp dönebilsin), URL'den temizle
  useEffect(() => {
    const c = joinCodeFromSearch(window.location.search);
    const y = connectFromSearch(window.location.search);
    if (c) savePendingJoin(c);
    if (y) savePendingConnect(true);
    if (c || y) window.history.replaceState(null, "", window.location.pathname);
  }, []);
  // "?connect=yahoo" (ana ekrandaki karttan, girişsizse giriş sonrası dönüşle): giriş yapılmış ve özellik açıksa otomatik Yahoo onayı
  useEffect(() => {
    if (!isLoggedIn || !status?.configured || !takePendingConnect()) return;
    savePendingConnect(false);                                          // döngü olmasın: önce temizle
    startYahooConnect(lang).catch((x) => setErr(x.message));
  }, [isLoggedIn, status?.configured]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!isLoggedIn || !status?.configured) return;
    (async () => {
      let joined = null;
      const code = takePendingJoin();
      if (code) {
        savePendingJoin("");
        try { joined = await fa.join(code); } catch (x) { setErr(x.message); }
      }
      try {
        const r = await fa.leagues();
        setLeagues(r.leagues);
        setSel((s) => joined?.id ?? s ?? r.leagues[0]?.id ?? null);
      } catch (x) { setErr(x.message); }
    })();
  }, [isLoggedIn, status?.configured]);
  useEffect(() => {
    setDraft(null); setInfo(null);
    if (sel == null) { setTeams([]); return; }
    fa.league(sel).then((r) => { setTeams(r.teams); setInfo({ league: r.league, members: r.members }); }).catch((x) => setErr(x.message));
  }, [sel]);

  const league = leagues.find((l) => l.id === sel);
  const isOwner = info?.league.role === "owner";
  const ready = teams.some((t) => t.is_mine && t.players.some((p) => p.player_id != null));
  const refreshAfterYahoo = async (leagueId) => {
    try {
      const r = await fa.leagues();
      setLeagues(r.leagues);
      if (leagueId === sel) {
        const x = await fa.league(leagueId);
        setTeams(x.teams); setInfo({ league: x.league, members: x.members });
      } else setSel(leagueId);
    } catch (x) { setErr(x.message); }
  };
  const claim = async (teamId) => {
    try { setTeams((await fa.setMyTeam(sel, teamId)).teams); } catch (x) { setErr(x.message); }
  };
  const del = async () => {
    if (!league || !window.confirm(t("fz.la.confirm_delete", { name: league.name }))) return;
    try { await fa.deleteLeague(league.id); const rest = leagues.filter((l) => l.id !== league.id); setLeagues(rest); setSel(rest[0]?.id ?? null); }
    catch (x) { setErr(x.message); }
  };
  const delTeam = async (t) => {
    try { setTeams((await fa.deleteTeam(sel, t.id)).teams); } catch (x) { setErr(x.message); }
  };

  const showApp = !!status && !isComingSoon(status) && isLoggedIn;
  const [chatOpen, setChatOpen] = useState(false);
  const vh = useVisualHeight(chatOpen);

  const head = (
    <>
      <SEO title={t("fz.la.seo_title")} description={t("fz.la.seo_desc")} />
      <h1 style={{ margin: 0 }}>{t("fz.la.seo_title")}</h1>
      {err && <Notice tone="err">{err}</Notice>}
    </>
  );
  if (!showApp) {
    return (
      <div className="fz-page" style={{ display: "grid", gap: 14, maxWidth: 820 }}>
        {head}
        {!status ? <span className="fz-sub">{t("fz.la.loading")}</span>
          : isComingSoon(status) ? <ComingSoon />
          : <div className="fz-card"><SignIn /></div>}
      </div>
    );
  }
  return (
    <div className="fz-page fa-split">
      <div className="fa-left">
        {head}
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <span className="fz-sub" style={{ fontSize: 13 }}>{quotaText(status.user_quota_left, t)}</span>
          {nearLimit(status) && <span className="fz-sub" style={{ fontSize: 13 }}>{t("fz.la.near_limit")}</span>}
        </div>
        {leagues.length > 0 && (
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <select className="fz-input" aria-label={t("fz.la.league_select")} value={sel ?? ""} onChange={(e) => setSel(Number(e.target.value))}>
              {leagues.map((l) => <option key={l.id} value={l.id}>{l.name} · {l.scoring}{l.role === "member" ? t("fz.la.shared") : ""}</option>)}
            </select>
            {isOwner && <button className="fz-btn quiet sm danger" onClick={del}>{t("fz.la.delete_league")}</button>}
          </div>
        )}
        <YahooPanel league={league} onImported={refreshAfterYahoo} />
        {leagues.length === 0
          ? <NewLeague onCreated={(l) => { setLeagues((x) => [l, ...x]); setSel(l.id); }} />
          : (
            <details className="fa-newleague">
              <summary className="fz-btn quiet sm" style={{ display: "inline-flex", alignItems: "center", minHeight: 44, cursor: "pointer" }}>{t("fz.la.add_another")}</summary>
              <NewLeague onCreated={(l) => { setLeagues((x) => [l, ...x]); setSel(l.id); }} />
            </details>
          )}
        {league && (
          <>
            {info && <Members league={info.league} members={info.members} onLeague={(p) => setInfo((i) => ({ ...i, league: { ...i.league, ...p } }))} />}
            {draft
              ? <DraftEditor key={draft.team_id ?? "new"} leagueId={league.id} draft={draft} onDiscard={() => setDraft(null)} onSaved={(r) => { setTeams(r.teams); setDraft(null); fa.league(league.id).then((x) => setInfo({ league: x.league, members: x.members })).catch(() => {}); }} />
              : <Upload leagueId={league.id} onDraft={setDraft} onQuota={setQuota} disabled={status.user_quota_left?.screenshot === 0} />}
            <div className="fa-teams">
              {teams.map((t) => <Roster key={t.id} team={t} isOwner={isOwner} onClaim={claim} onDelete={delTeam} onEdit={(tm) => setDraft({ team_id: tm.id, team_name: tm.name, is_mine: tm.is_mine, players: tm.players.map((p) => ({ ...p, matched_name: p.player_id != null ? p.raw_name : null })) })} />)}
            </div>
          </>
        )}
      </div>
      <aside className={`fa-side${chatOpen ? " open" : ""}`} style={chatOpen && vh ? { height: vh } : undefined}>
        <Chat leagueId={league?.id ?? null} ready={ready} onQuota={setQuota} onClose={() => setChatOpen(false)} />
      </aside>
      <button className="fa-fab" aria-label={t("fz.la.open_chat")} onClick={() => setChatOpen(true)}>
        <LineIcon name="chat" size={18} /> {t("fz.la.ask_btn")}
      </button>
    </div>
  );
}
