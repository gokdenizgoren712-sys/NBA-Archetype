import { useCallback, useEffect, useState } from "react";
import { buildImportBody } from "./importMatchBody.js";

// Katalog senkronu: sağlayıcı başına son tur ve "şimdi tara" düğmesi.
// Yeni bir yarışma eklendiğinde 6 saatlik turu beklememek için; sonuç ve
// atlanan yarışmalar (kimlik çözülemedi, ad uyuşmadı) burada görünür.
const LABEL = { nba: "NBA", euroleague: "EuroLeague", eurocup: "EuroCup", football: "Football (FotMob)",
  sofascore: "Volleyball + BSL (SofaScore)" };

export default function RankItSyncPanel({ token }) {
  const [health, setHealth] = useState(null);
  const [note, setNote] = useState("");

  const load = useCallback(() => {
    fetch("/api/rankit/sync-health").then((r) => r.json()).then(setHealth).catch(() => setNote("Could not load sync health."));
  }, []);
  useEffect(() => { load(); }, [load]);

  const start = async () => {
    setNote("");
    const r = await fetch("/api/rankit/admin/sync", { method: "POST", headers: { Authorization: `Bearer ${token}` } });
    const d = await r.json().catch(() => ({}));
    setNote(r.ok ? (d.started ? "Sync started. It can take a few minutes; refresh to see results." : d.reason) : (d.detail || "Could not start the sync."));
  };

  return (
    <>
    <section style={{ border: "1px solid var(--border)", borderRadius: "var(--radius-frame)", padding: 16, marginBottom: 18 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 10 }}>
        <strong style={{ color: "var(--text-primary)", fontSize: 14 }}>Catalog sync</strong>
        <button type="button" onClick={start} className="px-3 py-1.5 rounded-[var(--radius)] text-sm font-semibold"
          style={{ background: "var(--accent)", color: "#000" }}>Sync catalog now</button>
        <button type="button" onClick={load} className="px-3 py-1.5 rounded-[var(--radius)] text-sm"
          style={{ background: "var(--bg-elevated)", color: "var(--text-muted)", border: "1px solid var(--border)" }}>Refresh</button>
        {note && <span role="status" style={{ fontSize: 12, color: "var(--text-muted)" }}>{note}</span>}
      </div>
      {health && (
        <table style={{ width: "100%", fontSize: 12, color: "var(--text-muted)", borderCollapse: "collapse" }}>
          <thead><tr style={{ textAlign: "left" }}><th>Source</th><th>Last run</th><th>Matches</th><th>Notes</th></tr></thead>
          <tbody>
            {Object.entries(health.providers || {}).map(([name, p]) => (
              <tr key={name} style={{ borderTop: "1px solid var(--border)" }}>
                <td style={{ padding: "6px 6px 6px 0", color: "var(--text-primary)" }}>{LABEL[name] || name}</td>
                <td>{p.never_run ? "never" : `${p.last_run.ok ? "ok" : "failed"} · ${Number(p.last_run.age_hours).toFixed(1)}h ago`}</td>
                <td>{p.last_run?.matches ?? "—"}</td>
                <td style={{ maxWidth: 420, overflowWrap: "anywhere" }}>{p.last_run?.error || ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
    <ImportMatchForm token={token} />
    </>
  );
}

// Katalog kapsamı dışındaki tek maç (Throwback Thursday gibi): Sofascore olay kimliği
// ya da elle. "Preview" hiçbir şey yazmaz; maçın ekranda hangi tarihle çıkacağını gösterir.
// Kadro: satır başına bir oyuncu ("Tracy McGrady, 1" ya da "Yao Ming"); girilirse
// POTM / respect açılır (seçici yalnızca kadrodaki oyuncuları listeler).
const FIELD = { background: "var(--bg-elevated)", color: "var(--text-primary)", border: "1px solid var(--border)",
  borderRadius: "var(--radius-frame)", padding: "6px 8px", fontSize: 13, width: "100%" };
const EMPTY = { sofascore_event_id: "", sport: "Basketball", competition: "NBA", home_team: "", away_team: "",
  home_score: "", away_score: "", local_date: "", local_time: "", timezone: "America/Chicago", venue: "",
  home_lineup: "", away_lineup: "" };

function ImportMatchForm({ token }) {
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const set = (key) => (event) => setForm((f) => ({ ...f, [key]: event.target.value }));

  const send = async (dryRun) => {
    setBusy(true); setError(""); setResult(null);
    try {
      const r = await fetch("/api/rankit/admin/import-match", {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify(buildImportBody(form, dryRun)),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok) setResult(d); else setError(typeof d.detail === "string" ? d.detail : "Could not import the match.");
    } catch { setError("Could not reach the server."); }
    setBusy(false);
  };

  const label = { fontSize: 12, color: "var(--text-muted)", display: "grid", gap: 4 };
  return (
    <section style={{ border: "1px solid var(--border)", borderRadius: "var(--radius-frame)", padding: 16, marginBottom: 18 }}>
      <strong style={{ color: "var(--text-primary)", fontSize: 14 }}>Add a match</strong>
      <p style={{ fontSize: 12, color: "var(--text-muted)", margin: "4px 0 12px" }}>
        For matches the catalog does not cover (old games, one-offs). Re-sending the same match updates it.
        Leave the time empty when the tip-off is unknown: the match then shows its date only.
      </p>
      <div style={{ display: "grid", gap: 10, gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))" }}>
        <label style={label}>Sofascore event id (optional)<input style={FIELD} value={form.sofascore_event_id} onChange={set("sofascore_event_id")} inputMode="numeric" /></label>
        <label style={label}>Sport<select style={FIELD} value={form.sport} onChange={set("sport")}><option>Basketball</option><option>Volleyball</option></select></label>
        <label style={label}>Competition<input style={FIELD} value={form.competition} onChange={set("competition")} /></label>
        <label style={label}>Home team<input style={FIELD} value={form.home_team} onChange={set("home_team")} /></label>
        <label style={label}>Away team<input style={FIELD} value={form.away_team} onChange={set("away_team")} /></label>
        <label style={label}>Home score<input style={FIELD} value={form.home_score} onChange={set("home_score")} inputMode="numeric" /></label>
        <label style={label}>Away score<input style={FIELD} value={form.away_score} onChange={set("away_score")} inputMode="numeric" /></label>
        <label style={label}>Date at the arena<input style={FIELD} type="date" value={form.local_date} onChange={set("local_date")} /></label>
        <label style={label}>Tip-off time (optional)<input style={FIELD} type="time" value={form.local_time} onChange={set("local_time")} /></label>
        <label style={label}>Time zone (with a time)<input style={FIELD} value={form.timezone} onChange={set("timezone")} /></label>
        <label style={label}>Venue<input style={FIELD} value={form.venue} onChange={set("venue")} /></label>
      </div>
      <div style={{ display: "grid", gap: 10, gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", marginTop: 10 }}>
        <label style={label}>Home players who played (one per line, "Name, shirt")<textarea style={{ ...FIELD, minHeight: 90 }} value={form.home_lineup} onChange={set("home_lineup")} /></label>
        <label style={label}>Away players who played<textarea style={{ ...FIELD, minHeight: 90 }} value={form.away_lineup} onChange={set("away_lineup")} /></label>
      </div>
      <div style={{ display: "flex", gap: 10, marginTop: 12, flexWrap: "wrap", alignItems: "center" }}>
        <button type="button" disabled={busy} onClick={() => send(true)} className="px-3 py-1.5 rounded-[var(--radius)] text-sm"
          style={{ background: "var(--bg-elevated)", color: "var(--text-muted)", border: "1px solid var(--border)" }}>Preview</button>
        <button type="button" disabled={busy} onClick={() => send(false)} className="px-3 py-1.5 rounded-[var(--radius)] text-sm font-semibold"
          style={{ background: "var(--accent)", color: "#000" }}>Add match</button>
        {error && <span role="alert" style={{ fontSize: 12, color: "#f5402e" }}>{error}</span>}
      </div>
      {result && (
        <div role="status" style={{ marginTop: 12, fontSize: 12, color: "var(--text-muted)", lineHeight: 1.6 }}>
          <strong style={{ color: "var(--text-primary)" }}>
            {result.dry_run ? "Preview, nothing saved" : `Saved as match #${result.match_id}`}
          </strong>
          <div>{result.home_team} {result.home_score}–{result.away_score} {result.away_team} · {result.competition} {result.season} · source: {result.provider}</div>
          <div>Shows as: {Object.entries(result.displays_as || {}).map(([place, text]) => `${place} ${text}`).join(" · ")}</div>
          <div>{result.potm_opens ? `POTM opens (${result.lineup_players.home + result.lineup_players.away} players listed)` : "No players listed: POTM stays closed for this match."}</div>
          {result.new_teams?.length > 0 && <div>New team rows created: {result.new_teams.join(", ")}</div>}
        </div>
      )}
    </section>
  );
}
