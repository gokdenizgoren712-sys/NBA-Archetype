import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { SEO } from "../hooks/useSEO";
import { safeNextPath } from "../lib/safeNext";
import GoogleSignIn from "../components/GoogleSignIn";
import AuthLayout, { AuthField } from "../components/auth/AuthLayout";
import { useLang } from "../contexts/LanguageContext";
import { rich } from "../i18n/rich.jsx";
import { errorText } from "../i18n/apiError";

const BASE = "/api";

// Handoff 10c / mobil 20g — ortalı form, kenarlıksız dolgulu alanlar.
export default function Login() {
  const { login } = useAuth();
  const { t, tl } = useLang();
  const navigate   = useNavigate();
  const [searchParams] = useSearchParams();
  const expired = searchParams.get("expired") === "1";
  const nextPath = safeNextPath(searchParams.get("next"));
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      const res = await fetch(`${BASE}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(errorText(t, data) || t("auth.login.fail"));
      login(data.token, data.user);
      navigate(nextPath || (data.user.role === "admin" ? "/admin/articles" : "/profile"));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const reg = nextPath ? `/register?next=${encodeURIComponent(nextPath)}` : "/register";

  return (
    <>
      <SEO title={tl("Sign in")} description={t("auth.login.desc")} path="/login" noindex />
      <AuthLayout eyebrow={t("auth.login.eyebrow")} title={t("auth.login.title")} sub={t("auth.login.sub")}
        foot={rich(t("auth.login.foot"), { link: <Link to={reg}>{t("auth.login.create")}</Link> })}>
        {expired && <p className="au-note">{t("auth.login.expired")}</p>}
        <form onSubmit={submit} className="au-form" noValidate={false}>
          <AuthField label={t("auth.email")} type="email" required autoFocus autoComplete="email"
            value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} />
          <AuthField label={t("auth.password")} type="password" required autoComplete="current-password"
            aside={<Link to={nextPath ? `/forgot-password?next=${encodeURIComponent(nextPath)}` : "/forgot-password"}>{t("auth.login.forgot")}</Link>}
            value={form.password} onChange={e => setForm(f => ({ ...f, password: e.target.value }))} />
          {error && <p className="au-error" role="alert">{error}</p>}
          <button type="submit" disabled={loading} className="pa-btn primary s54 block au-cta">
            {loading ? t("auth.login.busy") : t("auth.login.title")}
          </button>
        </form>
        <GoogleSignIn successPath={nextPath} />
      </AuthLayout>
    </>
  );
}
