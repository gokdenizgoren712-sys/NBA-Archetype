// Fantasy ana ekranı: belirgin "Connect your Yahoo league" kartı. Yahoo salt-okunur bir LİG KAYNAĞIDIR (sitenin giriş yöntemi değil).
// Bağlı değil → bağlan (girişsizse önce giriş/kayıt, dönünce otomatik Yahoo onayı); bağlı → lig adı + son senkron + League Assistant'a git.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { fa, startYahooConnect, syncedText, yahooLoginPath } from "../../lib/fantasyAssistant";

export default function YahooCard() {
  const { isLoggedIn } = useAuth();
  const navigate = useNavigate();
  const [st, setSt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { fa.yahooStatus().then(setSt).catch(() => setSt({ configured: false })); }, [isLoggedIn]);
  if (!st?.configured) return null;                 // anahtarlar yoksa özellik gizli
  const connect = async () => {
    if (!isLoggedIn) { navigate(yahooLoginPath()); return; }
    setBusy(true); setErr("");
    try { await startYahooConnect(); } catch (x) { setErr(x.message); setBusy(false); }
  };
  const lg = st.leagues?.[0];
  return (
    <div className="fz-card" style={{ padding: 20, display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center", justifyContent: "space-between" }} data-testid="yahoo-card">
      <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 220, flex: 1 }}>
        <span className="fz-h3" style={{ fontSize: 17 }}>{st.connected ? "Yahoo league connected" : "Connect your Yahoo league"}</span>
        <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>
          {st.connected
            ? (lg ? `${lg.name} · ${syncedText(lg.synced_at)}${st.leagues.length > 1 ? ` · +${st.leagues.length - 1} more` : ""}` : "Pick which league to import in League Assistant.")
            : "Bring in your real rosters, scoring and this week's matchup — read-only. Use them in the simulator, trades and your weekly view."}
        </span>
        {err && <span role="alert" style={{ fontSize: 13, color: "var(--fz-bad, #f87171)" }}>{err}</span>}
      </div>
      {st.connected
        ? <button className="fz-gold" style={{ minHeight: 44 }} onClick={() => navigate("/basketball/fantasy/league-assistant")}>Open League Assistant</button>
        : <button className="fz-gold" style={{ minHeight: 44 }} disabled={busy} onClick={connect}>{busy ? "Opening Yahoo…" : "Connect Yahoo league"}</button>}
    </div>
  );
}
