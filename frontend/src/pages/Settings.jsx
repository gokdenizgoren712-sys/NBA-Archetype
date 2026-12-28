import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { useLang } from "../contexts/LanguageContext";
import { SEO } from "../hooks/useSEO";
import { Button, Field, Panel } from "../components/ui";
import GoogleSignIn, { GOOGLE_CONFIGURED } from "../components/GoogleSignIn";
import { fa } from "../lib/fantasyAssistant";
import "../components/auth/auth.css";
import "./settings.css";
import { errorText } from "../i18n/apiError";

// /settings (v3 Account Y1–Y4): Account · Security · Connections · Data & privacy.
// Yazma uçları hazır (B1–B4): kullanıcı adı, e-posta (onay bağlantılı), şifre, Google bağlantısı, veri dışa aktarma.
// Google bağlantısını kesme, veri dışa aktarma ve Yahoo (ertelendi) için uç nokta adı uydurulmadı: pasif kalır.
const WRITE_API = import.meta.env?.VITE_ACCOUNT_API !== "0";   // backend B1-B4 hazır: varsayılan açık, "0" kapatır
const TABS = ["account", "security", "connections", "data"];   // etiket: settings.tab.<k>

const maskEmail = (e = "") => { const [u, d] = e.split("@"); return d ? `${u.slice(0, 6)}${u.length > 6 ? "···" : ""}@${d}` : e; };
// since: ISO → "Aralık 2026" / "December 2026" (dile göre); fmtDate useLang()'ten gelir.
const since = (iso, fmtDate) => { const d = iso ? new Date(String(iso).replace(" ", "T") + (String(iso).includes("Z") ? "" : "Z")) : null; return d && !Number.isNaN(+d) ? fmtDate(d, { month: "long", year: "numeric" }) : null; };

function Row({ label, children, action }) {
  return (
    <div className="st-row">
      <div><span className="pa-eyebrow">{label}</span><div className="st-val">{children}</div></div>
      {action}
    </div>
  );
}

function EmailRow({ me, token }) {
  const { t } = useLang();
  const [edit, setEdit] = useState(false);
  const [val, setVal] = useState("");
  const [note, setNote] = useState(me.pending_email ? { type: "ok", text: t("settings.confirm_sent_to", { email: me.pending_email }) } : null);
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true); setNote(null);
    try {
      const r = await fetch("/api/account", { method: "PATCH", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ email: val.trim() }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(errorText(t, d) || t("settings.email_fail"));
      setNote({ type: "ok", text: t("settings.email_sent", { email: d.pending_email || val.trim() }) });
      setEdit(false); setVal("");
    } catch (e) { setNote({ type: "err", text: e.message }); } finally { setBusy(false); }
  };
  return (
    <>
      <Row label={t("settings.email")} action={!edit && <Button variant="quiet" onClick={() => setEdit(true)}>{t("settings.edit")}</Button>}>
        {maskEmail(me.email)}<small>{t("settings.email_used")}</small>
      </Row>
      {edit && (
        <>
          <Field label={t("settings.new_email")} type="email" autoComplete="email" value={val} onChange={(e) => setVal(e.target.value)} />
          <div className="st-actions">
            <Button variant="primary" disabled={busy || !/^\S+@\S+\.\S+$/.test(val.trim())} onClick={send}>{busy ? t("settings.sending") : t("settings.send_confirm")}</Button>
            <Button variant="quiet" onClick={() => { setEdit(false); setVal(""); }}>{t("settings.cancel")}</Button>
          </div>
        </>
      )}
      {note && <p className={`st-note ${note.type}`} role="status">{note.text}</p>}
    </>
  );
}

function AccountTab({ me, token, onSaved }) {
  const { lang, setLang, t, fmtDate } = useLang();
  const [name, setName] = useState(me.username);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const bad = !/^[A-Za-z0-9_]{3,24}$/.test(name);
  const dirty = name !== me.username;
  const save = async () => {
    setErr(""); setBusy(true);
    try {
      const r = await fetch("/api/account", { method: "PATCH", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ username: name }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(errorText(t, d) || t("settings.save_fail"));
      onSaved(d);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.profile")}</p>
        <div className="st-id">
          <span className="st-av">{me.username?.[0]?.toUpperCase()}</span>
          <div><h2>{me.username}</h2>{since(me.created_at, fmtDate) && <p>{t("settings.member_since", { date: since(me.created_at, fmtDate) })}</p>}</div>
        </div>
        {WRITE_API ? (
          <>
            <Field label={t("settings.username")} value={name} onChange={(e) => setName(e.target.value)}
              hint={t("settings.username_hint")}
              error={dirty && bad ? t("settings.username_hint") : err} />
            <div className="st-actions">
              <Button variant="primary" disabled={!dirty || bad || busy} onClick={save}>{busy ? t("settings.saving") : t("settings.save")}</Button>
              {dirty && <Button variant="quiet" onClick={() => { setName(me.username); setErr(""); }}>{t("settings.cancel")}</Button>}
            </div>
          </>
        ) : (
          <Row label={t("settings.username")}>{me.username}</Row>
        )}
        <EmailRow me={me} token={token} />
      </Panel>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.language")}</p>
        <Row label={t("settings.iface_lang")} action={
          <div className="pa-tabs seg" role="group" aria-label={t("settings.language")}>
            {["en", "tr"].map((l) => <button key={l} type="button" lang={l} className="pa-tab" aria-pressed={lang === l} onClick={() => lang !== l && setLang(l)}>{l.toUpperCase()}</button>)}
          </div>}>{" "}</Row>
      </Panel>
    </>
  );
}

function SecurityTab({ me, token, logout, onToken }) {
  const navigate = useNavigate();
  const { t, tl } = useLang();
  const [f, setF] = useState({ cur: "", next: "", rep: "" });
  const [msg, setMsg] = useState({ type: "", text: "" });
  const [busy, setBusy] = useState(false);
  const mismatch = f.rep && f.next !== f.rep;
  const short = f.next && f.next.length < 6;
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const update = async () => {
    setMsg({ type: "", text: "" }); setBusy(true);
    try {
      const r = await fetch("/api/account/change-password", { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ current_password: f.cur, new_password: f.next }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(errorText(t, d) || t("settings.pw_fail"));
      if (d.token) onToken(d.token);   // diğer oturumlar kapandı: yeni jeton saklanmazsa kullanıcı da düşer
      setF({ cur: "", next: "", rep: "" }); setMsg({ type: "ok", text: t("settings.pw_updated") });
    } catch (e) { setMsg({ type: "err", text: e.message }); } finally { setBusy(false); }
  };
  const reset = async () => {
    setMsg({ type: "", text: "" });
    try {
      const r = await fetch("/api/auth/forgot-password", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: me.email }) });
      setMsg(r.ok ? { type: "ok", text: t("auth.sent_b") } : { type: "err", text: t("auth.link_fail") });
    } catch { setMsg({ type: "err", text: t("auth.link_fail") }); }
  };
  return (
    <>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.password")}</p>
        {me.has_password ? (
          <>
            {WRITE_API ? (
              <>
                <Field label={t("settings.current_pw")} type="password" autoComplete="current-password" value={f.cur} onChange={set("cur")} />
                <Field label={t("settings.new_pw")} type="password" autoComplete="new-password" value={f.next} onChange={set("next")}
                  hint={t("auth.pw_hint", { min: 6, max: 18 })} error={short ? t("auth.pw_hint", { min: 6, max: 18 }) : ""} />
                <Field label={t("settings.repeat_pw")} type="password" autoComplete="new-password" value={f.rep} onChange={set("rep")}
                  error={mismatch ? t("settings.pw_mismatch") : ""} />
                <div className="st-actions">
                  <Button variant="primary" disabled={busy || !f.cur || !f.next || short || mismatch || !f.rep} onClick={update}>{busy ? t("settings.updating") : t("settings.update_pw")}</Button>
                  <button type="button" className="st-link" onClick={reset}>{t("settings.forgot_link")}</button>
                </div>
              </>
            ) : (
              <div className="st-actions">
                <Button variant="outline" onClick={reset}>{t("settings.send_reset")}</Button>
              </div>
            )}
          </>
        ) : (
          <p className="st-note">{t("settings.google_only")}</p>
        )}
        {msg.text && <p className={`st-note ${msg.type}`} role="status">{msg.text}</p>}
      </Panel>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.this_device")}</p>
        <Row label={t("settings.session")} action={<Button variant="outline" onClick={() => { logout(); navigate("/"); }}>{tl("Sign out")}</Button>}>
          {t("settings.signed_in_as", { name: me.username })}<small>{t("settings.stay_signed")}</small>
        </Row>
      </Panel>
    </>
  );
}

/** Yahoo Fantasy = bağlı KAYNAK (giriş yöntemi değil): durum + Disconnect. Anahtarlar yoksa satır gizli. */
function YahooRow() {
  const { t, tp } = useLang();
  const [st, setSt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { fa.yahooStatus().then(setSt).catch(() => setSt({ configured: false })); }, []);
  if (!st?.configured) return null;
  const disconnect = async () => {
    if (!window.confirm(t("settings.yahoo_confirm"))) return;
    setBusy(true); setErr("");
    try { await fa.yahooDisconnect(); setSt(await fa.yahooStatus()); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <Panel pad>
      <p className="pa-eyebrow">{t("settings.connected_accounts")}</p>
      <Row label="Yahoo Fantasy" action={st.connected
        ? <Button variant="outline" disabled={busy} onClick={disconnect}>{busy ? t("settings.working") : t("settings.disconnect")}</Button>
        : <Button as={Link} to="/basketball/fantasy" variant="quiet">{t("settings.connect")}</Button>}>
        {st.connected ? t("settings.yahoo_on") : t("settings.yahoo_off")}
        <small>{st.connected ? tp("settings.yahoo_leagues", st.leagues?.length || 0) : t("settings.yahoo_hint")}</small>
      </Row>
      {err && <p className="st-note err" role="alert">{err}</p>}
    </Panel>
  );
}

function ConnectionsTab({ me, token, onSaved }) {
  const { t } = useLang();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const unlink = async () => {
    setBusy(true); setErr("");
    try {
      const r = await fetch("/api/account/google/unlink", { method: "POST", headers: { Authorization: `Bearer ${token}` } });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(errorText(t, d) || t("settings.unlink_fail"));
      onSaved({ google_linked: false, google_email: null });
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.signin")}</p>
        <Row label="Google" action={me.google_linked && <Button variant="outline" disabled={busy || !me.has_password} onClick={unlink}>{busy ? t("settings.working") : t("settings.g_disconnect")}</Button>}>
          {me.google_linked ? (me.google_email ? t("settings.g_connected", { email: me.google_email }) : t("settings.google_on")) : t("settings.google_off")}
          <small>{me.has_password ? (me.google_linked ? t("settings.g_hint_on") : t("settings.g_hint_off")) : t("settings.g_only")}</small>
          {me.google_linked && me.google_email && me.email && me.google_email.toLowerCase() !== me.email.toLowerCase() && <small>{t("settings.g_other_email", { email: me.email })}</small>}
        </Row>
        {!me.google_linked && GOOGLE_CONFIGURED && <GoogleSignIn mode="link" onLinked={(d) => onSaved({ google_linked: true, google_email: d?.google_email ?? null })} />}
        {!me.google_linked && !GOOGLE_CONFIGURED && <p className="st-note">{t("settings.g_not_configured")}</p>}
        {err && <p className="st-note err" role="alert">{err}</p>}
      </Panel>
      <YahooRow />
      <Panel pad>
        <p className="pa-eyebrow">RankIt</p>
        <Row label="RankIt" action={<Button as={Link} to="/rankit" variant="quiet">{t("settings.open_rankit")}</Button>}>
          {t("settings.rankit_same")}<small>{t("settings.rankit_hint")}</small>
        </Row>
      </Panel>
    </>
  );
}

function DataTab({ me, token }) {
  const navigate = useNavigate();
  const { t, tl, fmtDate } = useLang();
  const [exp, setExp] = useState({ busy: false, type: "", text: "" });
  const requestExport = async () => {
    setExp({ busy: true, type: "", text: "" });
    try {
      const r = await fetch("/api/account/export", { method: "POST", headers: { Authorization: `Bearer ${token}` } });
      const d = await r.json().catch(() => ({}));
      if (r.status === 429) throw new Error(t("settings.export_429"));
      if (!r.ok) throw new Error(errorText(t, d) || t("settings.export_fail"));
      setExp({ busy: false, type: "ok", text: d.email ? t("settings.export_ok_to", { email: d.email }) : t("settings.export_ok") });
    } catch (e) { setExp({ busy: false, type: "err", text: e.message }); }
  };
  const legal = [[t("settings.legal_tos"), "/terms-of-service"], [t("settings.legal_privacy"), "/privacy-policy"], [tl("Community guidelines"), "/community-guidelines"]];
  return (
    <>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.legal")}</p>
        {legal.map(([l, to], i) => (
          <Row key={to} label={l} action={<Button as={Link} to={to} variant="quiet">{t("settings.view")}</Button>}>
            {i === 0 ? (me.terms_current ? (me.terms_accepted_at ? t("settings.accepted", { date: since(me.terms_accepted_at, fmtDate) || "" }) : t("settings.accepted_current")) : t("settings.newer_waiting")) : <>{" "}</>}
          </Row>
        ))}
      </Panel>
      <Panel pad>
        <p className="pa-eyebrow">{t("settings.your_data")}</p>
        <Row label={t("settings.download")} action={<Button variant="outline" disabled={exp.busy} onClick={requestExport}>{exp.busy ? t("settings.sending") : t("settings.request_export")}</Button>}>
          {t("settings.export_hint")}
        </Row>
        {exp.text && <p className={`st-note ${exp.type}`} role="status">{exp.text}</p>}
      </Panel>
      <Panel pad className="st-danger">
        <p className="pa-eyebrow">{t("settings.danger")}</p>
        <Row label={tl("Delete account")} action={<Button variant="outline" className="st-del" onClick={() => navigate("/account/delete")}>{tl("Delete account")}</Button>}>
          {t("settings.delete_hint")}
        </Row>
      </Panel>
    </>
  );
}

export default function Settings() {
  const { token, user, isLoggedIn, logout, login } = useAuth();
  const navigate = useNavigate();
  const { t } = useLang();
  const [params, setParams] = useSearchParams();
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "account";
  const [me, setMe] = useState(null);

  useEffect(() => { if (!isLoggedIn) navigate(`/login?next=${encodeURIComponent("/settings")}`, { replace: true }); }, [isLoggedIn, navigate]);
  useEffect(() => {
    if (!isLoggedIn) return;
    fetch("/api/auth/me", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null)).then(setMe).catch(() => setMe(null));
  }, [isLoggedIn, token]);

  if (!isLoggedIn) return null;
  return (
    <div className="st-page">
      <SEO title={t("nav.settings")} description={t("settings.desc")} path="/settings" noindex />
      <header><p className="pa-eyebrow">{t("settings.eyebrow")}</p><h1 className="pa-h1">{t("nav.settings")}</h1></header>
      <div className="st-grid">
        <nav className="st-nav" aria-label={t("settings.sections")}>
          {TABS.map((k) => (
            <button key={k} type="button" aria-current={tab === k ? "page" : undefined} onClick={() => setParams({ tab: k }, { replace: true })}>{t(`settings.tab.${k}`)}</button>
          ))}
        </nav>
        <div className="st-body">
          {!me ? <Panel pad><p className="st-note">{t("settings.loading")}</p></Panel>
            : tab === "account" ? <AccountTab me={me} token={token} onSaved={(d) => { setMe((m) => ({ ...m, ...d })); if (d.username && d.username !== user?.username) login(token, { ...user, username: d.username }); }} />
            : tab === "security" ? <SecurityTab me={me} token={token} logout={logout} onToken={(t) => login(t, user)} />
            : tab === "connections" ? <ConnectionsTab me={me} token={token} onSaved={(d) => setMe((m) => ({ ...m, ...d }))} />
            : <DataTab me={me} token={token} />}
        </div>
      </div>
    </div>
  );
}
