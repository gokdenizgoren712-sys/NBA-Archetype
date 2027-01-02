// "Roster: Latest mock · Assistant · Saved draft" seçici — useRosterSource ile birlikte (simülatör, takas, bu hafta).
// Sezon içindeyken "Rest of season | Full season" seçimi ve isteğe bağlı mevcut H2H galibiyetleri de burada.
import { useState } from "react";
import { useLang } from "../../contexts/LanguageContext";
import { syncedText } from "../../lib/fantasyAssistant";

function Records({ rs }) {
  const { t } = useLang();
  const { records, setRecords, teams, slot } = rs;
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState({});
  const filled = Object.values(records).some((v) => v !== "" && v != null);
  const toggle = () => { if (!open) setDraft(records); setOpen((o) => !o); };
  const n = Array.from({ length: teams }, (_, i) => draft[i + 1]).filter((v) => v !== "" && v != null).length;
  const partial = n > 0 && n < teams;
  const apply = () => { setRecords(n ? draft : {}); setOpen(false); };
  const clear = () => { setRecords({}); setDraft({}); setOpen(false); };
  return (
    <div style={{ position: "relative" }}>
      <button className="fz-btn sm" onClick={toggle} aria-expanded={open}>{filled ? t("fz.rs.records_added") : t("fz.rs.add_records")}</button>
      {open && (
        <div className="fz-card" style={{ position: "absolute", zIndex: 20, top: "calc(100% + 6px)", left: 0, width: 300, padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
          <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.5 }}>
            {t("fz.rs.records_help")}
          </span>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            {Array.from({ length: teams }, (_, i) => i + 1).map((n) => (
              <label key={n} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, fontSize: 13 }}>
                <span className={n === slot ? "" : "fz-muted"} style={n === slot ? { fontWeight: 600 } : undefined}>{n === slot ? t("fz.rs.you") : t("fz.rs.team_n", { n })}</span>
                <input type="number" inputMode="decimal" min="0" max="60" step="0.5" value={draft[n] ?? ""} aria-label={t("fz.rs.wins_for", { n })}
                  onChange={(e) => setDraft((d) => ({ ...d, [n]: e.target.value }))}
                  style={{ width: 56, background: "var(--field)", color: "inherit", border: "1px solid var(--line)", borderRadius: "var(--radius)", padding: "6px 8px", textAlign: "right" }} />
              </label>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", alignItems: "center" }}>
            {partial && <span className="fz-meta" style={{ marginRight: "auto" }}>{t("fz.rs.blank_left", { n: teams - n })}</span>}
            <button className="fz-btn sm" onClick={clear}>{t("fz.rs.clear")}</button>
            <button className="fz-btn sm light" onClick={apply} disabled={partial}>{t("fz.rs.apply")}</button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function RosterSourceBar({ rs, scope = true, records = true }) {
  const { t, tp, lang } = useLang();
  const { sources, src, setSrc, saved, savedId, loadSaved, isLoggedIn, yahoo } = rs;
  return (
    <div lang={lang} style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <span className="fz-meta">{t("fz.rs.roster")}</span>
        <div className="fz-seg dark scroll">
          {sources.map((s) => (
            <button key={s.k} className={src === s.k ? "on" : ""} disabled={!s.ok} onClick={() => setSrc(s.k)}
              title={s.ok ? undefined : s.hint}>{s.l}</button>
          ))}
        </div>
        {src === "saved" && (
          isLoggedIn ? (
            <select className="fz-btn sm" value={savedId || ""} onChange={(e) => loadSaved(Number(e.target.value))} aria-label={t("fz.rs.saved_draft")}>
              <option value="" disabled>{saved?.length ? t("fz.rs.pick_saved") : t("fz.rs.no_saved")}</option>
              {(saved || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          ) : <span className="fz-meta">{t("fz.rs.signin_saved")}</span>
        )}
        {src === "yahoo" && yahoo && (
          <span className="fz-meta">{yahoo.league_name} · {syncedText(yahoo.synced_at, Date.now(), t, tp)}{yahoo.dropped?.length ? t("fz.rs.left_out", { names: yahoo.dropped.join(", ") }) : ""}</span>
        )}
      </div>
      {scope && rs.inSeason && (
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span className="fz-meta">{t("fz.rs.scope")}</span>
          <div className="fz-seg dark">
            <button className={rs.scope === "rest" ? "on" : ""} onClick={() => rs.setScope("rest")} title={t("fz.rs.rest_title", { week: rs.restFrom })}>{t("fz.rs.rest")}</button>
            <button className={rs.scope === "full" ? "on" : ""} onClick={() => rs.setScope("full")} title={t("fz.rs.full_title")}>{t("fz.rs.full")}</button>
          </div>
          {records && rs.scope === "rest" && <Records rs={rs} />}
        </div>
      )}
    </div>
  );
}
