import { useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { SEO } from "../hooks/useSEO";
import { passwordProblem, PASSWORD_MIN, PASSWORD_MAX } from "../lib/passwordRules";
import { useLang } from "../contexts/LanguageContext";
import AuthLayout, { AuthField } from "../components/auth/AuthLayout";
import { errorText } from "../i18n/apiError";
import { pendingTake } from "../lib/appAuth";

// Handoff 17d (Reset) — ipucu ve eşleşme hatası alanların altında.
export default function ResetPassword() {
  const [params]    = useSearchParams();
  const { t } = useLang();
  const { login }   = useAuth();
  const navigate    = useNavigate();
  const resetToken  = params.get("token") || "";

  const [password, setPassword] = useState("");
  const [confirm, setConfirm]   = useState("");
  const [loading, setLoading]   = useState(false);
  const [error, setError]       = useState("");
  const [tried, setTried]       = useState(false);

  const pwLim = { min: PASSWORD_MIN, max: PASSWORD_MAX };
  const pwProblem = passwordProblem(password);
  const mismatch = confirm && password !== confirm;

  const submit = async (e) => {
    e.preventDefault();
    setTried(true); setError("");
    if (pwProblem || password !== confirm) return;
    setLoading(true);
    try {
      const res = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: resetToken, password }),
      });
      const d = await res.json();
      if (!res.ok) throw new Error(errorText(t, d) || t("auth.reset.fail"));
      login(d.token, d.user);
      navigate(pendingTake() || "/profile");      // eşlik uygulaması girişinden gelindiyse o ekrana dön
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  };

  if (!resetToken) return (
    <AuthLayout eyebrow={t("auth.forgot.eyebrow")} title={t("auth.reset.bad_title")} sub={t("auth.reset.bad_sub")}
      foot={<Link to="/login">{t("auth.back_to_signin")}</Link>}>
      <Link to="/forgot-password" className="pa-btn primary s54 block au-cta" style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>{t("auth.reset.request_new")}</Link>
    </AuthLayout>
  );

  return (
    <>
      <SEO title={t("auth.reset.title")} path="/reset-password" noindex />
      <AuthLayout eyebrow={t("auth.forgot.eyebrow")} title={t("auth.reset.title")} sub={t("auth.reset.sub")}
        foot={<Link to="/login">{t("auth.back_to_signin")}</Link>}>
        <form onSubmit={submit} className="au-form">
          <AuthField label={t("auth.new_password")} type="password" required autoFocus autoComplete="new-password"
            value={password} onChange={e => setPassword(e.target.value)}
            hint={t("auth.pw_hint", pwLim)} ok={!!password && !pwProblem} error={password && pwProblem && (tried || password.length > 18) ? t("auth.pw_problem", pwLim) : ""} />
          <AuthField label={t("auth.confirm_password")} type="password" required autoComplete="new-password"
            value={confirm} onChange={e => setConfirm(e.target.value)}
            error={mismatch && (tried || confirm.length >= password.length) ? t("auth.mismatch") : ""} />
          {error && <p className="au-error" role="alert">{error}</p>}
          <button type="submit" disabled={loading} className="pa-btn primary s54 block au-cta">{loading ? t("auth.reset.busy") : t("auth.reset.save")}</button>
        </form>
      </AuthLayout>
    </>
  );
}
