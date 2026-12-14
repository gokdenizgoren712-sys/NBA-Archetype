// Fantasy ana ekranı: belirgin "Connect your Yahoo league" kartı. Yahoo salt-okunur bir LİG KAYNAĞIDIR (sitenin giriş yöntemi değil).
// Bağlı değil → bağlan (girişsizse önce giriş/kayıt, dönünce otomatik Yahoo onayı); bağlı → lig adı + son senkron + League Assistant'a git.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { useLang } from "../../contexts/LanguageContext";
import { fa, startYahooConnect, syncedText, yahooLoginPath } from "../../lib/fantasyAssistant";

export default function YahooCard() {
  const { isLoggedIn } = useAuth();
  const navigate = useNavigate();
  const { t, tp, lang } = useLang();
  const [st, setSt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { fa.yahooStatus().then(setSt).catch(() => setSt({ configured: false })); }, [isLoggedIn]);
  if (!st?.configured) return null;                 // anahtarlar yoksa özellik gizli
  const connect = async () => {
    if (!isLoggedIn) { navigate(yahooLoginPath()); return; }
    setBusy(true); setErr("");
    try { await startYahooConnect(lang); } catch (x) { setErr(x.message); setBusy(false); }
  };
  const lg = st.leagues?.[0];
  return (
    <div className="fz-card" style={{ padding: 20, display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center", justifyContent: "space-between" }} data-testid="yahoo-card" lang={lang}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 220, flex: 1 }}>
        <span className="fz-h3" style={{ fontSize: 17 }}>{st.connected ? t("fz.yc.connected") : t("fz.yc.connect")}</span>
        <span className="fz-sub" style={{ fontSize: 13, lineHeight: 1.45 }}>
          {st.connected
            ? (lg ? `${lg.name} · ${syncedText(lg.synced_at, Date.now(), t, tp)}${st.leagues.length > 1 ? t("fz.yc.more", { n: st.leagues.length - 1 }) : ""}` : t("fz.yc.pick"))
            : t("fz.yc.pitch")}
        </span>
        {err && <span role="alert" style={{ fontSize: 13, color: "var(--fz-bad, #f87171)" }}>{err}</span>}
      </div>
      {st.connected
        ? <button className="fz-gold" style={{ minHeight: 44 }} onClick={() => navigate("/basketball/fantasy/league-assistant")}>{t("fz.yc.open")}</button>
        : <button className="fz-gold" style={{ minHeight: 44 }} disabled={busy} onClick={connect}>{busy ? t("fz.yc.opening") : t("fz.yc.btn")}</button>}
    </div>
  );
}
