import { useEffect, useState } from "react";
import { useAuth } from "../../contexts/AuthContext";
import AdminLayout, { authFetch } from "./AdminLayout";
import { ErrorState } from "../../components/states/States";

// ── Admin · Arcade balance (İŞ-22) ──────────────────────────────────────────
// Canlı Big Games dengesi, mevcut tablolardan (hesap/replay yok; sunucuda 10 dk önbellek).
// Bayrak: kırmızı = %95 güven aralığı hedef bandın tamamen dışında, sarı = nokta dışında ama aralık bandı kesiyor,
// gri = N<30 (yetersiz veri). Admin sayfaları İngilizce (i18n dışı), diğer admin sayfalarıyla aynı.

const FLAG = {
  ok: { c: "#4ade80", t: "On target" },
  warn: { c: "#facc15", t: "Watch" },
  bad: { c: "#f87171", t: "Off target" },
  insufficient: { c: "var(--text-muted)", t: "Insufficient data" },
};
const pct = (x) => (x == null ? "—" : `${(x * 100).toFixed(1)}%`);
const ci = (a, f = pct) => (a ? `${f(a[0])} – ${f(a[1])}` : "—");
const MODE_LABEL = { single: "Vs AI", history: "History ladder", daily: "Daily", room: "Rooms (friend + ranked)", cup: "Cups", total_vs_ai: "All vs-AI modes" };
const CLASS_LABEL = { carrier: "Ball handler", finisher: "Finisher", defense: "Defense", system: "System" };

function Flag({ flag }) {
  const f = FLAG[flag] || FLAG.insufficient;
  return <span className="ad-status" style={{ "--c": f.c }} data-flag={flag}><i />{f.t}</span>;
}

function Table({ cols, head, rows }) {
  return (
    <div className="ad-table ab-table" style={{ "--cols": cols }}>
      <div className="ad-th card">{head.map((h) => <span key={h}>{h}</span>)}</div>
      {rows.map((r) => <div key={r.key} className="ad-tr card">{r.cells.map((c, i) => <span key={i}>{c}</span>)}</div>)}
    </div>
  );
}

export default function ArcadeBalance() {
  const { token } = useAuth();
  const [days, setDays] = useState(7);
  const [got, setGot] = useState({ key: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    authFetch(`/admin/arcade-balance?days=${days}`, token)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d) => { if (live) setGot({ key: days, data: d }); })
      .catch(() => { if (live) setGot({ key: days, error: true }); });
    return () => { live = false; };
  }, [days, token, tick]);

  const loading = got.key !== days;
  const d = !loading && !got.error ? got.data : null;
  const aside = (
    <nav className="cs-tabs" aria-label="Window" style={{ margin: 0 }}>
      {[7, 30].map((n) => <button key={n} type="button" className={days === n ? "on" : ""} aria-pressed={days === n} onClick={() => setDays(n)}>{n} days</button>)}
    </nav>
  );

  return (
    <AdminLayout title="Arcade balance" aside={aside} wide>
      {loading && <p className="ad-note" role="status">Loading…</p>}
      {!loading && got.error && <ErrorState onRetry={() => { setGot({ key: null }); setTick((n) => n + 1); }} />}
      {d && <Body d={d} />}
    </AdminLayout>
  );
}

function Body({ d }) {
  const f = d.franchise, c = f.campaign, jc = f.jokers.campaign, js = f.jokers.short;
  const lean = d.duel.class_lean;
  return (
    <div className="ab-page">
      <p className="ad-note">
        Last {d.days} days from existing tables (no recomputation){d.cached ? ", cached" : ""} · generated {d.generated_at} · flags need N ≥ {d.min_n}.
      </p>

      <section className="cs-block" aria-label="Franchise campaign">
        <div className="ad-h2"><b>Franchise · campaign (10 seasons)</b><span className="ad-note">{c.n} finished runs</span></div>
        <Table cols="minmax(0,1.3fr) minmax(0,1fr) minmax(0,1.3fr) minmax(0,1fr) 160px"
          head={["Metric", "Value", "95% interval", "Target", "Status"]}
          rows={[
            { key: "t", cells: ["Titles per run", c.titles_mean ?? "—", ci(c.titles_ci, (x) => x), "1 – 2", <Flag key="f" flag={c.flags.titles} />] },
            { key: "z", cells: ["Runs with 0 titles", pct(c.zero_rate), ci(c.zero_ci), "≤ 45%", <Flag key="f" flag={c.flags.zero} />] },
            { key: "d", cells: ["Titles 0 / 1 / 2 / 3+", `${c.dist["0"]} / ${c.dist["1"]} / ${c.dist["2"]} / ${c.dist["3+"]}`, "", "", ""] },
          ]} />
      </section>

      <section className="cs-block" aria-label="Franchise jokers">
        <div className="ad-h2"><b>Franchise · joker pick rates</b><span className="ad-note">share of runs that picked each joker</span></div>
        {[["10-season campaign", jc], ["5-season (daily + older runs)", js]].map(([name, j]) => (
          <div key={name} style={{ marginBottom: 18 }}>
            <p className="ad-note" style={{ marginBottom: 6 }}>
              <b>{name}</b> · {j.n} runs · most picked {pct(j.max_rate)} {j.max_ci ? `(${ci(j.max_ci)})` : ""} · target ≤ {pct(j.target_max)} · <Flag flag={j.flag} />
            </p>
            {j.top.length > 0 && (
              <Table cols="minmax(0,2fr) 90px 90px" head={["Joker", "Picks", "Rate"]}
                rows={j.top.map((x) => ({ key: x.id, cells: [x.id, x.picks, pct(x.rate)] }))} />
            )}
          </div>
        ))}
        {Object.keys(f.other_modes).length > 0 && <p className="ad-note">Other 10-season modes (not scored): {Object.entries(f.other_modes).map(([m, n]) => `${m} ${n}`).join(", ")}</p>}
      </section>

      <section className="cs-block" aria-label="Card Duel modes">
        <div className="ad-h2"><b>Card Duel · finished matches</b></div>
        <Table cols="minmax(0,1.6fr) 80px 110px minmax(0,1fr) 160px" head={["Mode", "N", "Win rate", "95% interval", "Status"]}
          rows={Object.entries(d.duel.modes).map(([k, m]) => ({
            key: k, cells: [MODE_LABEL[k] || k, m.n, m.win_rate == null ? "n/a (human vs human)" : pct(m.win_rate), ci(m.win_ci), <Flag key="f" flag={m.flag} />],
          }))} />
      </section>

      <section className="cs-block" aria-label="Class lean">
        <div className="ad-h2"><b>Card Duel · class lean</b><span className="ad-note">{d.duel.lean_matches} matches with deck snapshots · target {d.duel.lean_band[0]} – {d.duel.lean_band[1]}</span></div>
        <Table cols="minmax(0,1.3fr) 80px 90px minmax(0,1fr) minmax(0,1.4fr) 160px"
          head={["Class", "N", "Win rate", "95% interval", "Human side only (more cards than AI)", "Status"]}
          rows={Object.entries(lean).map(([g, x]) => ({
            key: g, cells: [CLASS_LABEL[g] || g, x.n, pct(x.rate), ci(x.ci),
              `${pct(x.human.rate)} · N ${x.human.n} · ${ci(x.human.ci)}`, <Flag key="f" flag={x.flag} />],
          }))} />
        <p className="ad-note ab-note">{d.duel.note}</p>
      </section>
    </div>
  );
}
