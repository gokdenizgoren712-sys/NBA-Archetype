import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import AuthLayout, { AuthField } from "../components/auth/AuthLayout";
import { useLang } from "../contexts/LanguageContext";
import { rich } from "../i18n/rich.jsx";
import { errorText } from "../i18n/apiError";
import { safeNextPath } from "../lib/safeNext";

// Handoff 17d (Forgot). Hesabın var olup olmadığını söylemiyoruz — gönderildi
// ekranı her durumda aynı (e-posta avlamaya karşı).
export default function ForgotPassword() {
  const { t } = useLang();
  const [searchParams] = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const signin = nextPath ? `/login?next=${encodeURIComponent(nextPath)}` : "/login";
  const [email, setEmail]     = useState("");
  const [sent, setSent]       = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true); setError("");
    try {
      const res = await fetch("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const d = await res.json();
      if (!res.ok) throw new Error(errorText(t, d) || t("auth.link_fail"));
      setSent(true);
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  };

  return (
    <>
      <SEO title={t("auth.forgot.title")} path="/forgot-password" noindex />
      <AuthLayout eyebrow={t("auth.forgot.eyebrow")} title={sent ? t("auth.forgot.title_sent") : t("auth.forgot.title")}
        sub={sent ? null : t("auth.forgot.sub")}
        foot={rich(t("auth.forgot.foot"), { link: <Link to={signin}>{t("auth.back_to_signin")}</Link> })}>
        {sent ? (
          <div className="au-sent" role="status">
            <b>{t("auth.sent_b")}</b>
            <span>{t("auth.forgot.sent_s")}</span>
          </div>
        ) : (
          <form onSubmit={submit} className="au-form">
            <AuthField label={t("auth.email")} type="email" required autoFocus autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} />
            {error && <p className="au-error" role="alert">{error}</p>}
            <button type="submit" disabled={loading} className="pa-btn primary s54 block au-cta">{loading ? t("auth.forgot.busy") : t("auth.forgot.send")}</button>
          </form>
        )}
      </AuthLayout>
    </>
  );
}
