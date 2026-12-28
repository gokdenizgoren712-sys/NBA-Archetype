import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { SEO } from "../hooks/useSEO";
import { safeNextPath } from "../lib/safeNext";
import GoogleSignIn from "../components/GoogleSignIn";
import { passwordProblem, PASSWORD_MIN, PASSWORD_MAX } from "../lib/passwordRules";
import { useLang } from "../contexts/LanguageContext";
import { rich } from "../i18n/rich.jsx";
import En from "../components/En";
import AuthLayout, { AuthField } from "../components/auth/AuthLayout";
import { errorText } from "../i18n/apiError";

const BASE = "/api";

// Handoff 17d (Register) — kurallar alanın altında satır içi: şifre ipucu
// yazdıkça yeşile döner ya da kırmızı uyarıya; eşleşmeyen onay altında söylenir.
export default function Register() {
  const { login } = useAuth();
  const { t, tl } = useLang();
  const navigate   = useNavigate();
  const [searchParams] = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const [form, setForm] = useState({ email: "", username: "", password: "", confirm: "" });
  const [error, setError]   = useState("");
  const [loading, setLoading] = useState(false);
  const [tried, setTried] = useState(false);
  // Zorunlu onay (mağaza UGC şartı): şartlar + Community Guidelines.
  const [agreed, setAgreed] = useState(false);

  const pwProblem = passwordProblem(form.password);
  const mismatch = form.confirm && form.password !== form.confirm;
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setTried(true);
    if (pwProblem || form.password !== form.confirm) return;
    if (!agreed) { setError(t("auth.register.agree_err")); return; }
    setLoading(true);
    try {
      const res = await fetch(`${BASE}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.email, username: form.username, password: form.password, accept_terms: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(errorText(t, data) || t("auth.register.fail"));
      login(data.token, data.user);
      navigate(nextPath || (data.user.role === "admin" ? "/admin/articles" : "/profile"));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const signin = nextPath ? `/login?next=${encodeURIComponent(nextPath)}` : "/login";
  const pwLim = { min: PASSWORD_MIN, max: PASSWORD_MAX };
  const pwHint = t("auth.pw_hint", pwLim);
  const pwMsg = pwProblem ? t("auth.pw_problem", pwLim) : "";
  const pwShowErr = form.password && pwProblem && (tried || form.password.length > 18);

  return (
    <>
      <SEO title={tl("Create account")} description={t("auth.register.desc")} path="/register" noindex />
      <AuthLayout eyebrow={rich(t("auth.register.eyebrow"), { brand: <En>Primary Arch</En> })} title={t("auth.register.title")} sub={t("auth.register.sub")}
        foot={rich(t("auth.register.foot"), { link: <Link to={signin}>{tl("Sign in")}</Link> })}>
        <form onSubmit={submit} className="au-form">
          <AuthField label={t("auth.email")} type="email" required autoComplete="email" value={form.email} onChange={set("email")} />
          <AuthField label={t("auth.username")} required autoComplete="username" value={form.username} onChange={set("username")} />
          <AuthField label={t("auth.password")} type="password" required autoComplete="new-password" value={form.password} onChange={set("password")}
            hint={pwHint} ok={!!form.password && !pwProblem} error={pwShowErr ? pwMsg : ""} />
          <AuthField label={t("auth.confirm_password")} type="password" required autoComplete="new-password" value={form.confirm} onChange={set("confirm")}
            error={mismatch && (tried || form.confirm.length >= form.password.length) ? t("auth.mismatch") : ""} />

          <label className="au-check">
            <input type="checkbox" required checked={agreed} onChange={e => setAgreed(e.target.checked)} />
            <span>
              {rich(t("auth.register.agree"), {
                tos: <Link to="/terms-of-service" target="_blank">{t("auth.register.tos")}</Link>,
                guidelines: <Link to="/community-guidelines" target="_blank">{t("auth.register.guidelines")}</Link>,
              })}
            </span>
          </label>

          {error && <p className="au-error" role="alert">{error}</p>}
          <button type="submit" disabled={loading} className="pa-btn primary s54 block au-cta">
            {loading ? t("auth.register.busy") : tl("Create account")}
          </button>
        </form>
        <GoogleSignIn successPath={nextPath} />
      </AuthLayout>
    </>
  );
}
