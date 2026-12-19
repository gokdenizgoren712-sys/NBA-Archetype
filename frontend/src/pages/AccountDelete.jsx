// Hesap silme — Primary Arch hesabı ve ona bağlı her şey (RankIt dahil).
// Google Play, hesap açılan uygulamalarda web'den de silme yolu istiyor: Play
// Console'daki "hesap silme bağlantısı" bu sayfa (/account/delete). Aynı işlem
// uygulamada RankIt → Profile → Settings içinde.
// Sunucu yeniden doğrulama ister: şifreli hesapta şifre, Google hesabında
// kullanıcı adı (api/main.py delete_own_account).
import { useEffect, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { SEO } from "../hooks/useSEO";
import { Button, Field, Panel } from "../components/ui";
import { useLang } from "../contexts/LanguageContext";
import { rich } from "../i18n/rich.jsx";
import En from "../components/En";
import "./settings.css";
import { errorText } from "../i18n/apiError";

export default function AccountDelete() {
  const { token, isLoggedIn, logout } = useAuth();
  const navigate = useNavigate();
  const { t, tl } = useLang();
  const [me, setMe] = useState(null);
  const [value, setValue] = useState("");
  const [state, setState] = useState("idle");   // idle | working | done
  const [error, setError] = useState("");

  // Silme bitince logout() oturumu kapatır; o an login'e atılmasın, onay görünsün.
  useEffect(() => {
    if (!isLoggedIn && state !== "done") navigate(`/login?next=${encodeURIComponent("/account/delete")}`, { replace: true });
  }, [isLoggedIn, navigate, state]);

  useEffect(() => {
    if (!isLoggedIn) return;
    fetch("/api/auth/me", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null)).then(setMe).catch(() => setMe(null));
  }, [isLoggedIn, token]);

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setState("working");
    try {
      const body = me?.has_password ? { password: value } : { confirm: value };
      const res = await fetch("/api/account/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(errorText(t, data) || t("delete.fail"));
      setState("done");
      logout();
    } catch (err) {
      setError(err.message); setState("idle");
    }
  };

  if (state === "done") return (
    <div className="ad-gone pa-grid">
      <section>
        <p className="pa-eyebrow">{t("delete.gone_eyebrow")}</p>
        <h1 className="pa-h1">{t("delete.gone_a")}<br />{t("delete.gone_b")}</h1>
        <p className="pa-sys-body" style={{ textAlign: "center" }}>{t("delete.gone_body")}</p>
        <Button as={Link} to="/" variant="outline">{rich(t("delete.back"), { brand: <En>Primary Arch</En> })}</Button>
      </section>
    </div>
  );

  if (!isLoggedIn) return null;
  return (
    <>
    <SEO title={tl("Delete account")} description={t("delete.desc")} path="/account/delete" noindex />
    <div className="ad-page">
      <Panel pad className="ad-card">
        <h1 className="ad-h1">{tl("Delete account")}</h1>
        <p>
          {me ? <>{rich(t("delete.signed_as"), { name: <strong>@{me.username}</strong> })} </> : null}
          {t("delete.intro")}
        </p>
        <ul>
          <li>{t("delete.li1")}</li>
          <li>{t("delete.li2")}</li>
          <li>{t("delete.li3")}</li>
        </ul>
        <p>{t("delete.note")}</p>
        <form onSubmit={submit}>
          <Field label={me?.has_password ? t("delete.label_pw") : me ? t("delete.label_name_with", { name: me.username }) : t("delete.label_name")}
            required autoComplete={me?.has_password ? "current-password" : "off"} type={me?.has_password ? "password" : "text"}
            value={value} onChange={(e) => setValue(e.target.value)} error={error} />
          <Button type="submit" variant="outline" size={54} block className="ad-del" disabled={!me || !value || state === "working"}>
            {state === "working" ? t("delete.busy") : t("delete.btn")}
          </Button>
          <Link to="/settings?tab=data" className="ad-keep">{t("delete.keep")}</Link>
        </form>
      </Panel>
    </div>
    </>
  );
}
