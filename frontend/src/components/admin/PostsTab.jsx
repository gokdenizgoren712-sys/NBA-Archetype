// Content Studio "Posts": sosyal medya gönderi takvimi (liste + hafta), sonuç rakamları, takipçi kaydı, CSV.
// Sunucu: api/social_posts.py. Çakışma (409): kimsenin düzenlemesi sessizce ezilmez.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { authFetch, ago } from "../../pages/admin/AdminLayout";
import { downloadCsv } from "../../lib/contentCsv";
import {
  STATUSES, FORMATS, RESULT_FIELDS, toForm, toPayload, weekDays, addDays, todayLocal, exportTable, decodeCsv, errorText, differences,
} from "../../lib/posts";
import { EmptyState, ErrorState, SkeletonRows } from "../states/States";

const STATUS_NAME = Object.fromEntries(STATUSES);
const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const shortDay = (iso) => (iso ? `${MONTH[+iso.slice(5, 7) - 1]} ${+iso.slice(8)}` : "No date");
const num = (v) => (v === null || v === undefined ? "–" : Number(v).toLocaleString("en-US"));

async function api(path, token, opts) {
  try {
    const r = await authFetch(`/admin/content${path}`, token, opts);
    return { ok: r.ok, status: r.status, data: await r.json().catch(() => ({})) };
  } catch {
    return { ok: false, status: 0, data: { detail: "Network error. Your changes are still here; try again." } };
  }
}

const Status = ({ value }) => <span className={`cs-status ${value}`}><i aria-hidden="true" />{STATUS_NAME[value] || value}</span>;

function Editor({ initial, owners, token, onDone, onCancel }) {
  const [form, setForm] = useState(() => toForm(initial));
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }));
  const hasResults = RESULT_FIELDS.some(([k]) => form[k] !== "") || !!form.traffic_sources;

  const save = async (version = form.version) => {
    const { body, error: bad } = toPayload({ ...form, version });
    if (bad) { setError(bad); return; }
    setBusy(true); setError("");
    const r = await api(form.id ? `/posts/${form.id}` : "/posts", token, { method: form.id ? "PUT" : "POST", body: JSON.stringify(body) });
    setBusy(false);
    if (r.ok) onDone("Saved.");
    else if (r.status === 409) setConflict(r.data.current);
    else setError(errorText(r.data));
  };
  const remove = async () => {
    setBusy(true); setError("");
    const r = await api(`/posts/${form.id}?version=${form.version}`, token, { method: "DELETE" });
    setBusy(false);
    if (r.ok) onDone("Deleted.");
    else if (r.status === 409) { setConflict(r.data.current); setConfirmDelete(false); }
    else setError(errorText(r.data));
  };

  const field = (k, label, props = {}, cls) => (
    <label className={cls}>{label}<input type="text" value={form[k]} onChange={set(k)} {...props} /></label>
  );

  return (
    <form className="cs-editor" aria-label={form.id ? "Edit post" : "New post"} onSubmit={e => { e.preventDefault(); save(); }}>
      <div className="ad-h2"><b>{form.id ? "Edit post" : "New post"}</b>
        {initial.updated_by && <span>Last saved by {initial.updated_by}, {ago(initial.updated_at)}</span>}
      </div>

      {conflict && (
        <div className="cs-conflict" role="alert">
          <b>Not saved: {conflict.updated_by || "someone else"} changed this post {ago(conflict.updated_at)}.</b>
          {differences(form, conflict).map(([label, value]) => <span key={label}>Theirs, {label}: {value}</span>)}
          <div className="cs-row">
            <button type="button" className="ad-sm" onClick={() => { setForm(toForm(conflict)); setConflict(null); }}>Load their version (drop mine)</button>
            <button type="button" className="ad-sm bad" onClick={() => { const v = conflict.version; setForm(f => ({ ...f, version: v })); setConflict(null); save(v); }}>Replace theirs with mine</button>
          </div>
        </div>
      )}

      <div className="cs-form">
        {field("title", "Title", { maxLength: 200, required: true }, "wide")}
        <label>Status
          <select value={form.status} onChange={set("status")}>{STATUSES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
        </label>
        <label>Format
          <select value={form.format} onChange={set("format")}>
            <option value="">Not set</option>
            {FORMATS.map(f => <option key={f} value={f}>{f}</option>)}
          </select>
        </label>
        <label>Date<input type="date" value={form.planned_date} onChange={set("planned_date")} /></label>
        <label>Time<input type="time" value={form.planned_time} onChange={set("planned_time")} /></label>
        {field("owner", "Owner", { maxLength: 60, list: "cs-owners" })}
        <datalist id="cs-owners">{owners.map(o => <option key={o} value={o} />)}</datalist>
        {field("ext_no", "# (sheet number)", { maxLength: 20, inputMode: "numeric" })}
        <label className="wide">Caption<textarea rows={4} maxLength={5000} value={form.caption} onChange={set("caption")} /></label>
        {field("ig_url", "Instagram link", { maxLength: 500, placeholder: "https://", inputMode: "url" }, "wide")}
        <label className="wide">Notes<textarea rows={2} maxLength={5000} value={form.notes} onChange={set("notes")} /></label>
      </div>

      <details className="cs-more" open={!!form.link_table || undefined}>
        <summary>Linked site data</summary>
        <div className="cs-form">
          {field("link_tab", "Tab", { maxLength: 20 })}
          {field("link_table", "Table", { maxLength: 40 })}
          {field("link_period", "Day or week", { maxLength: 20 })}
          {field("link_player", "Player", { maxLength: 100 })}
        </div>
      </details>

      <details className="cs-more" open={hasResults || initial.status === "posted" || undefined}>
        <summary>Results</summary>
        <div className="cs-form results">
          {RESULT_FIELDS.map(([k, label]) => <label key={k}>{label}<input type="text" inputMode="decimal" value={form[k]} onChange={set(k)} /></label>)}
          <label className="wide">Traffic sources<textarea rows={2} maxLength={1000} value={form.traffic_sources} onChange={set("traffic_sources")} /></label>
        </div>
      </details>

      {error && <p className="cs-error" role="alert">{error}</p>}
      <div className="cs-row">
        <button type="submit" className="ad-btn" disabled={busy}>{busy ? "Saving…" : "Save post"}</button>
        <button type="button" className="ad-btn ghost" onClick={onCancel}>Cancel</button>
        {form.id && (confirmDelete
          ? <button type="button" className="ad-sm bad" onClick={remove} disabled={busy}>Delete this post for everyone</button>
          : <button type="button" className="ad-link bad" onClick={() => setConfirmDelete(true)}>Delete</button>)}
      </div>
    </form>
  );
}

const ACTION = { new: "New", update: "Update", same: "No change", error: "Skipped" };

function ImportPanel({ file, token, onDone, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { preview, csv, name } = file;
  const pending = preview.counts.new + preview.counts.update;
  const save = async () => {
    setBusy(true);
    const r = await api("/posts/import", token, { method: "POST", body: JSON.stringify({ csv, dry_run: false }) });
    setBusy(false);
    if (r.ok) onDone(`Imported: ${r.data.counts.new} new, ${r.data.counts.update} updated.`);
    else setError(errorText(r.data));
  };
  return (
    <section className="cs-editor" aria-label="CSV preview">
      <div className="ad-h2"><b>Import preview</b><span>{name}</span></div>
      <p className="ad-note">
        {preview.counts.new} new · {preview.counts.update} to update · {preview.counts.same} unchanged · {preview.counts.error} skipped.
        Empty cells never erase saved values.
        {preview.ignored.length > 0 && ` Ignored columns: ${preview.ignored.join(", ")}.`}
      </p>
      <div className="cs-import-rows" tabIndex={0} aria-label="Rows in the file">
        {preview.rows.map(r => (
          <div key={r.line} className={`cs-import-row ${r.action}`}>
            <span className="act">{ACTION[r.action]}</span>
            <span>{shortDay(r.values.planned_date)}</span>
            <span className="ttl">{r.values.title || (r.values.followers !== undefined ? `${num(r.values.followers)} followers` : `Line ${r.line}`)}</span>
            <span className="info">{[...r.errors, ...r.warnings, r.changed.length ? `Changes: ${r.changed.join(", ")}` : ""].filter(Boolean).join(" · ")}</span>
          </div>
        ))}
      </div>
      {error && <p className="cs-error" role="alert">{error}</p>}
      <div className="cs-row">
        <button className="ad-btn" onClick={save} disabled={busy || !pending}>{busy ? "Saving…" : `Save ${pending} row${pending === 1 ? "" : "s"}`}</button>
        <button className="ad-btn ghost" onClick={onClose}>Cancel</button>
      </div>
    </section>
  );
}

function Followers({ rows, token, onDone, onError }) {
  const [day, setDay] = useState(todayLocal);
  const [count, setCount] = useState("");
  const send = async (path, opts) => {
    const r = await api(path, token, opts);
    if (r.ok) { setCount(""); onDone(""); } else onError(errorText(r.data));
  };
  return (
    <section className="cs-followers" aria-label="Followers">
      <div className="ad-h2"><b>Followers</b></div>
      <form className="cs-row end" onSubmit={e => { e.preventDefault(); send("/followers", { method: "PUT", body: JSON.stringify({ day, followers: Number(count) }) }); }}>
        <label>Date<input type="date" value={day} onChange={e => setDay(e.target.value)} required /></label>
        <label>Followers<input type="number" min="0" step="1" value={count} onChange={e => setCount(e.target.value)} required /></label>
        <button className="ad-sm" type="submit">Save count</button>
      </form>
      {rows.slice(0, 8).map((f, i) => {
        const prev = rows[i + 1];
        const diff = prev ? f.followers - prev.followers : null;
        return (
          <div key={f.day} className="cs-follow-row">
            <span>{shortDay(f.day)}, {f.day.slice(0, 4)}</span>
            <b>{num(f.followers)}</b>
            <span>{diff === null ? "" : diff > 0 ? `+${num(diff)}` : num(diff)}</span>
            <button className="ad-link bad" onClick={() => send(`/followers/${f.day}`, { method: "DELETE" })} aria-label={`Remove count for ${f.day}`}>Remove</button>
          </div>
        );
      })}
    </section>
  );
}

export default function PostsTab({ token, draft }) {
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [tick, setTick] = useState(0);
  const [view, setView] = useState("list");
  const [status, setStatus] = useState("");
  const [anchor, setAnchor] = useState(todayLocal);
  const [editing, setEditing] = useState(draft || null);
  const [file, setFile] = useState(null);
  const [msg, setMsg] = useState("");
  const opened = useRef(0);
  const reload = useCallback(() => setTick(t => t + 1), []);

  useEffect(() => {
    let live = true;
    api("/posts", token).then(r => {
      if (!live) return;
      if (r.ok) { setData(r.data); setLoadError(""); } else setLoadError(errorText(r.data));
    });
    return () => { live = false; };
  }, [token, tick]);

  const posts = useMemo(() => data?.posts || [], [data]);
  const owners = useMemo(() => [...new Set(posts.map(p => p.owner).filter(Boolean))].sort(), [posts]);
  const shown = status ? posts.filter(p => p.status === status) : posts;
  const days = weekDays(anchor);

  // Başka gönderiyi açınca düzenleyici sıfırdan kurulsun (key)
  const open = (p) => { setFile(null); setMsg(""); setEditing({ ...p, _k: ++opened.current }); };
  const done = (text) => { setEditing(null); setFile(null); setMsg(text); reload(); };

  const pick = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    setMsg(""); setEditing(null); setFile(null);
    if (f.size > 900_000) { setMsg("That file is too large (limit 900 KB)."); return; }
    const csv = decodeCsv(await f.arrayBuffer());
    const r = await api("/posts/import", token, { method: "POST", body: JSON.stringify({ csv, dry_run: true }) });
    if (r.ok) setFile({ csv, name: f.name, preview: r.data });
    else setMsg(errorText(r.data));
  };

  if (!data) return loadError ? <ErrorState title="Couldn't load posts" body={loadError} onRetry={reload} /> : <SkeletonRows count={6} height={44} />;

  const entry = (p) => (
    <button key={p.id} className="cs-entry" onClick={() => open(p)}>
      <span className="ttl">{p.title}</span>
      <span className="meta"><Status value={p.status} />{[p.planned_time, p.format, p.owner].filter(Boolean).join(" · ")}</span>
    </button>
  );

  return (
    <>
      <div className="cs-toolbar">
        <div className="ad-subtabs" role="group" aria-label="View">
          {[["list", "List"], ["week", "Week"]].map(([k, n]) => <button key={k} className={view === k ? "on" : ""} aria-pressed={view === k} onClick={() => setView(k)}>{n}</button>)}
        </div>
        {view === "list" ? (
          <label>Status
            <select value={status} onChange={e => setStatus(e.target.value)}>
              <option value="">All ({posts.length})</option>
              {STATUSES.map(([k, n]) => <option key={k} value={k}>{n} ({posts.filter(p => p.status === k).length})</option>)}
            </select>
          </label>
        ) : (
          <div className="cs-row">
            <button className="ad-sm" onClick={() => setAnchor(addDays(days[0], -7))}>Previous</button>
            <span className="cs-range">{shortDay(days[0])} – {shortDay(days[6])}, {days[6].slice(0, 4)}</span>
            <button className="ad-sm" onClick={() => setAnchor(addDays(days[0], 7))}>Next</button>
            <button className="ad-link" onClick={() => setAnchor(todayLocal())}>This week</button>
          </div>
        )}
        <div className="cs-row cs-tools">
          <button className="ad-btn" onClick={() => open({})}>New post</button>
          <label className="ad-sm cs-file">Import CSV<input type="file" accept=".csv,text/csv" onChange={pick} /></label>
          <button className="ad-sm" onClick={() => downloadCsv(exportTable(posts), "posts", todayLocal())} disabled={!posts.length}>Export CSV</button>
        </div>
      </div>
      {msg && <p className="ad-note cs-msg" role="status">{msg}</p>}
      {loadError && <p className="cs-error" role="alert">{loadError}</p>}

      {editing && <Editor key={editing._k || "draft"} initial={editing} owners={owners} token={token} onDone={done} onCancel={() => { setEditing(null); reload(); }} />}
      {file && <ImportPanel file={file} token={token} onDone={done} onClose={() => setFile(null)} />}

      {view === "list" ? (
        !shown.length ? (
          <EmptyState tint="var(--text-primary)" title={posts.length ? "No posts with this status" : "No posts yet"}
            body={posts.length ? "Pick another status." : "Add a post, or import the spreadsheet as a CSV file."} />
        ) : (
          <div className="cs-posts">
            <div className="cs-post head" aria-hidden="true">
              <span>Date</span><span>Post</span><span>Status</span><span>Format</span><span>Owner</span><span className="r">Views</span><span className="r">Engagement</span>
            </div>
            {shown.map(p => (
              <button key={p.id} className="cs-post" onClick={() => open(p)}>
                <span className="date">{shortDay(p.planned_date)}{p.planned_time ? ` ${p.planned_time}` : ""}</span>
                <span className="ttl">{p.title}</span>
                <span className="st"><Status value={p.status} /></span>
                <span className="fmt">{p.format}</span>
                <span className="own">{p.owner}</span>
                <span className="r views" data-label="Views">{num(p.views)}</span>
                <span className="r eng" data-label="Engagement">{p.engagement_pct === null ? "–" : `${p.engagement_pct}%`}</span>
              </button>
            ))}
          </div>
        )
      ) : (
        <>
          <div className="cs-week">
            {days.map((d, i) => (
              <section key={d} className={`cs-day${d === todayLocal() ? " today" : ""}`} aria-label={`${DOW[i]} ${shortDay(d)}`}>
                <header><b>{DOW[i]} {+d.slice(8)}</b><button className="ad-link" onClick={() => open({ planned_date: d })} aria-label={`Add a post on ${shortDay(d)}`}>Add</button></header>
                {posts.filter(p => p.planned_date === d).sort((a, b) => String(a.planned_time || "").localeCompare(String(b.planned_time || ""))).map(entry)}
              </section>
            ))}
          </div>
          {posts.some(p => !p.planned_date) && (
            <section className="cs-undated" aria-label="Posts without a date">
              <div className="ad-h2"><b>No date yet</b></div>
              <div>{posts.filter(p => !p.planned_date).map(entry)}</div>
            </section>
          )}
        </>
      )}

      <Followers rows={data.followers || []} token={token} onDone={reload} onError={setMsg} />
    </>
  );
}
