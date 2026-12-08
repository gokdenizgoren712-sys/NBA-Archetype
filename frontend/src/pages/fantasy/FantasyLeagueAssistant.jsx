// Fantasy Assistant — kullanıcının GERÇEK ligi: ekran görüntüsü → taslak kadro → onay → sohbet.
// Hesap sunucuda deterministik; model yalnız seçer ve gerekçe yazar (api/fantasy_assistant.py).
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { SEO } from "../../hooks/useSEO";
import {
  SUGGESTIONS, assistantNext, draftToPayload, fa, inviteUrl, isComingSoon, joinCodeFromSearch, nearLimit, quotaText, savePendingJoin,
  takePendingJoin, trimHistory, unmatchedCount, updatedText, validateImage,
} from "../../lib/fantasyAssistant";
import { SignInPrompt } from "./ui";

const PLATFORMS = [["espn", "ESPN"], ["yahoo", "Yahoo"], ["sleeper", "Sleeper"], ["other", "Other"]];
const SCORING = [["9-cat", "9-cat"], ["8-cat", "8-cat"], ["roto", "Roto"], ["points", "Points"]];

function Notice({ children, tone }) {
  return <div className="fz-state" role={tone === "err" ? "alert" : "status"}><span className={`b ${tone || ""}`}>{children}</span></div>;
}

function ComingSoon() {
  return (
    <div className="fz-card" style={{ textAlign: "center", padding: "36px 22px" }}>
      <h2 style={{ margin: 0 }}>Fantasy Assistant — coming soon</h2>
      <p className="fz-sub" style={{ maxWidth: 460, margin: "10px auto 0" }}>
        Upload screenshots of your real league, and get trade ideas and the best free agents for your team.
        We're getting it ready.
      </p>
    </div>
  );
}

function NewLeague({ onCreated }) {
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
      <strong>Add your league</strong>
      <input className="fz-input" aria-label="League name" placeholder="League name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <select className="fz-input" aria-label="Platform" value={platform} onChange={(e) => setPlatform(e.target.value)}>
          {PLATFORMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select className="fz-input" aria-label="Scoring" value={scoring} onChange={(e) => setScoring(e.target.value)}>
          {SCORING.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <button className="fz-btn light" disabled={busy || !name.trim()}>{busy ? "Creating…" : "Create league"}</button>
      </div>
      {err && <Notice tone="err">{err}</Notice>}
    </form>
  );
}

/** Taslak kadro tablosu: isimleri düzelt, satır sil, "benim takımım" işaretle, onayla. */
function DraftEditor({ leagueId, draft, onSaved, onDiscard }) {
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
      <strong>{draft.team_id ? "Edit roster" : "Review the roster we read"}</strong>
      <span className="fz-sub" style={{ fontSize: 13 }}>
        Check the names — fix anything wrong, then confirm. Nothing is saved until you do.
        {missing > 0 && ` ${missing} name${missing > 1 ? "s" : ""} couldn't be matched to a player yet.`}
      </span>
      <input className="fz-input" aria-label="Team name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
      <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 14 }}>
        <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> This is my team
      </label>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
        <thead><tr style={{ textAlign: "left" }}><th>Name on screen</th><th>Matched player</th><th /></tr></thead>
        <tbody>
          {rows.map((p, i) => (
            <tr key={i}>
              <td><input className="fz-input" aria-label={`Player ${i + 1}`} value={p.raw_name} onChange={(e) => edit(i, e.target.value)} /></td>
              <td>{p.edited ? <span className="fz-sub">will re-match</span> : p.player_id != null ? p.matched_name : <span style={{ color: "var(--fz-bad, #f87171)" }}>No match</span>}</td>
              <td><button className="fz-btn quiet sm" aria-label={`Remove ${p.raw_name}`} onClick={() => setRows((r) => r.filter((_, j) => j !== i))}>✕</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <button className="fz-btn quiet sm" style={{ justifySelf: "start" }} onClick={() => setRows((r) => [...r, { raw_name: "", player_id: null, edited: true }])}>+ Add player</button>
      {err && <Notice tone="err">{err}</Notice>}
      <div style={{ display: "flex", gap: 8 }}>
        <button className="fz-btn light" disabled={busy || !name.trim() || !rows.some((r) => r.raw_name.trim())} onClick={save}>{busy ? "Saving…" : "Confirm roster"}</button>
        <button className="fz-btn quiet" onClick={onDiscard}>Discard</button>
      </div>
    </div>
  );
}

function Upload({ leagueId, onDraft, onQuota, disabled }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const input = useRef(null);
  const pick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    const bad = validateImage(file);
    if (bad) { setErr(bad); return; }
    setBusy(true); setErr("");
    try { const d = await fa.screenshot(leagueId, file); onQuota(d.user_quota_left); onDraft(d); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <div className="fz-card" style={{ display: "grid", gap: 8 }}>
      <strong>Add a team from a screenshot</strong>
      <span className="fz-sub" style={{ fontSize: 13 }}>Upload a screenshot of one team's roster page. Do this for your team and the others in your league. We read the names and throw the image away.</span>
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden onChange={pick} />
      <button className="fz-btn" style={{ justifySelf: "start" }} disabled={busy || disabled} onClick={() => input.current?.click()}>{busy ? "Reading screenshot…" : "Upload screenshot"}</button>
      {err && <Notice tone="err">{err}</Notice>}
    </div>
  );
}

function Chat({ leagueId, ready, onQuota, onClose }) {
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
      const r = await fa.chat({ league_id: leagueId, message, history });
      onQuota(r.user_quota_left);
      setMsgs((m) => [...m, { role: "assistant", content: r.answer }]);
    } catch (x) {
      setMsgs((m) => [...m, { role: "assistant", content: x.message, error: true }]);
    } finally { setBusy(false); }
  }, [busy, msgs, leagueId, onQuota]);
  return (
    <section className="fa-chat" aria-label="Assistant chat">
      <header className="fa-chat-head">
        <strong style={{ flex: 1 }}>Ask your assistant</strong>
        {onClose && <button className="fa-chat-close" aria-label="Close chat" onClick={onClose}>✕</button>}
      </header>
      <div className="fa-chat-msgs" aria-live="polite">
        {!ready && <span className="fz-sub" style={{ fontSize: 13 }}>
          {leagueId == null ? "Create or join a league to start chatting."
            : 'Add your team (or pick it with "This is my team") to start chatting.'}</span>}
        {msgs.map((m, i) => (
          <div key={i} className={`fa-msg ${m.role}${m.error ? " err" : ""}`}>{m.content}</div>
        ))}
        {busy && <span className="fz-sub" style={{ fontSize: 13 }}>Thinking…</span>}
        <div ref={end} />
      </div>
      {ready && msgs.length === 0 && (
        <div className="fa-chat-sugg">
          {SUGGESTIONS.map((q) => <button key={q} className="fz-btn quiet sm" onClick={() => send(q)}>{q}</button>)}
        </div>
      )}
      <form className="fa-chat-form" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <input className="fz-input" style={{ flex: 1, minWidth: 0 }} aria-label="Message" placeholder="Ask about trades or free agents…" maxLength={1000}
          value={text} disabled={!ready} onChange={(e) => setText(e.target.value)} />
        <button className="fz-btn light" disabled={!ready || busy || !text.trim()}>Send</button>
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
  const pending = takePendingJoin();
  return <SignInPrompt next={assistantNext(pending)}
    text={pending ? "Sign in to join the shared league — you'll be added automatically." : "Sign in to add your league and chat with the assistant."} />;
}

function Roster({ team, isOwner, onEdit, onDelete, onClaim }) {
  const info = updatedText(team);
  const taken = team.claimed_by && !team.is_mine;
  return (
    <div className="fz-card" style={{ display: "grid", gap: 6 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <strong style={{ flex: 1 }}>{team.name}{team.is_mine ? " · yours" : taken ? ` · ${team.claimed_by}` : ""}</strong>
        {team.is_mine
          ? <button className="fz-btn quiet sm" onClick={() => onClaim(null)}>Not my team</button>
          : !taken && <button className="fz-btn quiet sm" onClick={() => onClaim(team.id)}>This is my team</button>}
        <button className="fz-btn quiet sm" onClick={() => onEdit(team)}>Edit</button>
        {isOwner && <button className="fz-btn quiet sm danger" onClick={() => onDelete(team)}>Remove</button>}
      </div>
      <span className="fz-sub" style={{ fontSize: 13 }}>{team.players.map((p) => p.raw_name).join(" · ") || "Empty roster"}</span>
      {info && <span className="fz-sub" style={{ fontSize: 12 }}>{info}</span>}
    </div>
  );
}

/** Sahip: davet linki (kopyala / yenile / iptal). Herkes: üye listesi. */
function Members({ league, members, onLeague }) {
  const [msg, setMsg] = useState("");
  const code = league.invite_code;
  const url = inviteUrl(window.location.origin, code);
  const act = async (fn, ok) => {
    try { const r = await fn(); onLeague({ invite_code: r.invite_code }); setMsg(ok); } catch (x) { setMsg(x.message); }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setMsg("Invite link copied."); } catch { setMsg(url); }
  };
  return (
    <div className="fz-card" style={{ display: "grid", gap: 8 }}>
      <strong>League members</strong>
      <span className="fz-sub" style={{ fontSize: 13 }}>
        {members.map((m) => `${m.username}${m.role === "owner" ? " (owner)" : ""}`).join(" · ")}
      </span>
      {league.role === "owner" && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {code
            ? <>
                <button className="fz-btn light sm" onClick={copy}>Invite — copy link</button>
                <button className="fz-btn quiet sm" onClick={() => act(() => fa.rotateInvite(league.id), "New link created — the old one no longer works.")}>New link</button>
                <button className="fz-btn quiet sm danger" onClick={() => act(() => fa.revokeInvite(league.id), "Invite link turned off.")}>Turn off</button>
              </>
            : <button className="fz-btn light sm" onClick={() => act(() => fa.rotateInvite(league.id), "Invite link created.")}>Create invite link</button>}
        </div>
      )}
      <span className="fz-sub" style={{ fontSize: 12 }}>Everyone in the league shares the rosters; your chat and your team choice stay your own.</span>
      {msg && <span className="fz-sub" role="status" style={{ fontSize: 13, wordBreak: "break-all" }}>{msg}</span>}
    </div>
  );
}

export default function FantasyLeagueAssistant() {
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
    if (c) { savePendingJoin(c); window.history.replaceState(null, "", window.location.pathname); }
  }, []);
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
  const claim = async (teamId) => {
    try { setTeams((await fa.setMyTeam(sel, teamId)).teams); } catch (x) { setErr(x.message); }
  };
  const del = async () => {
    if (!league || !window.confirm(`Delete "${league.name}" and its rosters?`)) return;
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
      <SEO title="Fantasy Assistant" description="Trade ideas and the best free agents for your real fantasy basketball league." />
      <h1 style={{ margin: 0 }}>Fantasy Assistant</h1>
      {err && <Notice tone="err">{err}</Notice>}
    </>
  );
  if (!showApp) {
    return (
      <div className="fz-page" style={{ display: "grid", gap: 14, maxWidth: 820 }}>
        {head}
        {!status ? <span className="fz-sub">Loading…</span>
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
          <span className="fz-sub" style={{ fontSize: 13 }}>{quotaText(status.user_quota_left)}</span>
          {nearLimit(status) && <span className="fz-sub" style={{ fontSize: 13 }}>· The assistant is close to its monthly limit.</span>}
        </div>
        {leagues.length > 0 && (
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <select className="fz-input" aria-label="League" value={sel ?? ""} onChange={(e) => setSel(Number(e.target.value))}>
              {leagues.map((l) => <option key={l.id} value={l.id}>{l.name} · {l.scoring}{l.role === "member" ? " · shared" : ""}</option>)}
            </select>
            {isOwner && <button className="fz-btn quiet sm danger" onClick={del}>Delete league</button>}
          </div>
        )}
        {leagues.length === 0
          ? <NewLeague onCreated={(l) => { setLeagues((x) => [l, ...x]); setSel(l.id); }} />
          : (
            <details className="fa-newleague">
              <summary className="fz-btn quiet sm" style={{ display: "inline-flex", alignItems: "center", minHeight: 44, cursor: "pointer" }}>+ Add another league</summary>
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
      <button className="fa-fab" aria-label="Open assistant chat" onClick={() => setChatOpen(true)}>
        <span aria-hidden="true">💬</span> Ask assistant
      </button>
    </div>
  );
}
