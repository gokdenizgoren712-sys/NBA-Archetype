import { useState, useEffect } from "react";
import { useAuth } from "../../contexts/AuthContext";
import AdminLayout, { authFetch, ago } from "./AdminLayout";
import { fantasyTables } from "../../lib/fantasyTables";
import ContentTable from "../../components/admin/ContentTable";
import PostsTab from "../../components/admin/PostsTab";
import { EmptyState, ErrorState, SkeletonRows } from "../../components/states/States";

// ── Admin · Content Studio ───────────────────────────────────────────────────
// Sosyal medya için tekrarlanan veri tabloları: mevcut veriyi okur, dış istek ve model çağrısı yok.
// Sunucu: api/content_studio.py (dün gece / geçen hafta), api/content_sync.py (günlük maç kaydı).
// Fantasy sekmesi (api/fantasy_week.py): GET /admin/content/fantasy-week?week=YYYY-Www →
// {title, week, range, completed, snapshot, sections:[{id,title,columns:[{key,label,type}],rows,note?}]};
// GET /admin/content/fantasy-week/weeks → {weeks:[{week,start,end,completed,snapshot}]} (seçici).
// sections aynı tablo bileşeniyle çizilir (type → hizalama). Veri yoksa (404/503) sekme "not available yet" der.
const TABS = [["night", "Last night"], ["week", "Last week"], ["fantasy", "Fantasy"], ["posts", "Posts"]];
const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const short = (iso) => { const [, m, d] = String(iso).split("-"); return `${MONTH[+m - 1]} ${+d}`; };
const weekLabel = (start) => {
  const [y, m, d] = start.split("-").map(Number);
  const end = new Date(Date.UTC(y, m - 1, d + 6)).toISOString().slice(0, 10);
  return `${short(start)} – ${short(end)}`;
};

async function getJson(path, token) {
  try {
    const r = await authFetch(path, token);
    const body = await r.json().catch(() => ({}));
    return { ok: r.ok, status: r.status, data: body };
  } catch {
    return { ok: false, status: 0, data: {} };
  }
}

export default function ContentStudio() {
  const { token } = useAuth();
  const [tab, setTab] = useState("night");
  const [status, setStatus] = useState(null);
  const [date, setDate] = useState("");
  const [weekStart, setWeekStart] = useState("");
  const [fantasyWeek, setFantasyWeek] = useState("");
  const [fWeeks, setFWeeks] = useState([]);
  const [got, setGot] = useState({ key: "", tab: "", ok: false, status: 0, data: null });
  const [msg, setMsg] = useState("");
  const [tick, setTick] = useState(0);
  const [draft, setDraft] = useState(null);     // tablodan/karttan "Create post"
  const openTab = (k) => { setDraft(null); setTab(k); };
  const createPost = (link) => { setDraft(link); setTab("posts"); };

  useEffect(() => {
    let live = true;
    getJson("/admin/content/status", token).then(r => { if (live && r.ok) setStatus(r.data); });
    return () => { live = false; };
  }, [token, tick]);

  useEffect(() => {
    if (tab !== "fantasy") return undefined;
    let live = true;
    getJson("/admin/content/fantasy-week/weeks", token).then(r => { if (live && r.ok) setFWeeks(r.data?.weeks || []); });
    return () => { live = false; };
  }, [tab, token, tick]);

  // Yükleniyor durumu isteğin anahtarından TÜRER (efekt içinde senkron setState yok)
  const reqKey = `${tab}|${date}|${weekStart}|${fantasyWeek}|${tick}`;
  useEffect(() => {
    if (tab === "posts") return undefined;
    let live = true;
    const q = {
      night: `/admin/content/last-night${date ? `?date=${date}` : ""}`,
      week: `/admin/content/last-week${weekStart ? `?start=${weekStart}` : ""}`,
      fantasy: `/admin/content/fantasy-week${fantasyWeek ? `?week=${encodeURIComponent(fantasyWeek)}` : ""}`,
    }[tab];
    getJson(q, token).then(r => { if (live) setGot({ key: reqKey, tab, ok: r.ok, status: r.status, data: r.data }); });
    return () => { live = false; };
  }, [tab, date, weekStart, fantasyWeek, token, reqKey]);

  const loading = got.key !== reqKey;
  const data = got.tab === tab && got.ok ? got.data : null;
  const state = { loading, code: got.status, error: !loading && !got.ok ? (got.data?.detail || "Request failed") : null };

  const refresh = async () => {
    setMsg("");
    const r = await authFetch("/admin/content/refresh", token, { method: "POST" });
    const d = await r.json().catch(() => ({}));
    setMsg(d.ok ? "Fetch started. Reload in a minute." : (d.reason || d.detail || "Could not start the fetch."));
    if (d.ok) setTimeout(() => setTick(t => t + 1), 20000);
  };

  const label = tab === "night" ? (data?.date || date || "latest")
    : tab === "week" ? (data?.start ? `${data.start}` : weekStart || "latest") : (data?.week || fantasyWeek || "latest");
  const kind = { night: "Last night", week: "Last week", fantasy: "Fantasy week" }[tab];
  const job = status?.job;
  const shown = tab === "fantasy" ? fantasyTables(data?.sections) : (data?.tables || []);
  // Paylaşım kartındaki tarih/hafta ve gönderi bağlantısı
  const source = { tab, date: data?.date, start: data?.start, end: data?.end, week: data?.week };

  const aside = (
    <>
      <span className="ad-note">
        {status?.fetched_at ? `Game log updated ${ago(status.fetched_at)}` : "No game log yet"}
        {job?.running ? " · fetching…" : ""}
      </span>
      <button className="ad-btn ghost" onClick={refresh} disabled={job?.running}>Refresh game log</button>
    </>
  );

  return (
    <AdminLayout title="Content Studio" aside={aside}>
      <nav className="cs-tabs" aria-label="Content sections">
        {TABS.map(([k, name]) => (
          <button key={k} className={tab === k ? "on" : ""} aria-pressed={tab === k} onClick={() => openTab(k)}>{name}</button>
        ))}
      </nav>
      {msg && <p className="ad-note" role="status" style={{ marginBottom: 12 }}>{msg}</p>}
      {job?.last_error && <p className="ad-note" role="status" style={{ marginBottom: 12 }}>Last fetch failed: {job.last_error}</p>}

      {tab === "posts" ? <PostsTab token={token} draft={draft} /> : <>
      <div className="cs-toolbar">
        {tab === "night" && (
          <label>Game day
            <select value={date || data?.date || ""} onChange={e => setDate(e.target.value)} disabled={!data?.dates?.length}>
              {(data?.dates || []).map(d => <option key={d} value={d}>{d}</option>)}
            </select>
          </label>
        )}
        {tab === "week" && (
          <>
            <label>Week (Sun – Sat, ET)
              <select value={weekStart || data?.start || ""} onChange={e => setWeekStart(e.target.value)} disabled={!data?.weeks?.length}>
                {(data?.weeks || []).map(w => <option key={w} value={w}>{weekLabel(w)}{w === data?.default_start ? " (last completed)" : ""}</option>)}
              </select>
            </label>
            <label>Any date in the week
              <input type="date" value={weekStart} onChange={e => setWeekStart(e.target.value)} />
            </label>
            {data?.snapshot && <span className="ad-note">Saved snapshot from {ago(data.snapshot.created_at)}</span>}
          </>
        )}
        {tab === "fantasy" && fWeeks.length > 0 && (
          <label>Fantasy week
            <select value={fantasyWeek || data?.week || ""} onChange={e => setFantasyWeek(e.target.value)}>
              {fWeeks.map(w => (
                <option key={w.week} value={w.week}>
                  {w.week} · {short(w.start)} – {short(w.end)}{w.completed ? "" : " (in progress)"}{w.snapshot ? " · saved" : ""}
                </option>
              ))}
            </select>
          </label>
        )}
        {tab === "fantasy" && data?.range && (
          <span className="ad-note">{data.range}{data.completed === false ? " · week in progress" : ""}</span>
        )}
        {data?.summary && (
          <span className="ad-note">
            {data.summary.games} games · {data.summary.players} players
            {data.summary.triple_doubles ? ` · ${data.summary.triple_doubles} triple-double${data.summary.triple_doubles > 1 ? "s" : ""}` : ""}
          </span>
        )}
      </div>

      {state.loading ? <SkeletonRows count={8} height={44} />
        : state.error ? (
          tab === "fantasy" && [404, 503].includes(state.code)
            ? <EmptyState tint="var(--text-primary)" title="Fantasy week table is not available yet"
                body="This tab fills in as soon as the Fantasy weekly data is published. Nothing to do on your side." />
            : <ErrorState title={state.code === 503 ? "No game log yet" : "Couldn't load this table"} body={state.error}
                onRetry={() => setTick(t => t + 1)} />
        )
        : !shown.length ? (
          <EmptyState tint="var(--text-primary)" title="No games in this period"
            body={tab === "week" ? "Pick another week. Weeks run Sunday to Saturday (Eastern time)." : "Pick another game day."} />
        ) : shown.map(t => (
          <ContentTable key={`${tab}:${t.key}`} table={t} kind={kind} label={label} source={source} onPost={createPost} />
        ))}
      </>}
    </AdminLayout>
  );
}
