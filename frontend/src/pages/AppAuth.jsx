import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { useLang } from "../contexts/LanguageContext";
import { SEO } from "../hooks/useSEO";
import AuthLayout from "../components/auth/AuthLayout";
import GoogleSignIn, { GOOGLE_CONFIGURED } from "../components/GoogleSignIn";
import { errorText } from "../i18n/apiError";
import { appAuthBackPath, parseAppAuth, pendingClear, pendingSet, safeDeepLink } from "../lib/appAuth";

// Eşlik uygulamaları için "sitede giriş → uygulamaya dön" ekranı. /rankit/mobile-auth (RankIt) ayrı ve değişmez.
// Kod YALNIZ kullanıcı düğmeye basınca istenir; dönüş adresi yalnız sunucunun verdiği deep_link (URL'den adres/scheme alınmaz).
const LINK_CODES = new Set(["auth.unknown_app", "auth.app_pkce_required", "auth.invalid_app_challenge"]);
const HINT_MS = 3500;           // uygulama açılmadıysa "kurulu olmayabilir" ipucu

export default function AppAuth() {
  const { token, user, isLoggedIn, logout } = useAuth();
  const { t } = useLang();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const link = useMemo(() => parseAppAuth(params), [params]);
  const [state, setState] = useState("idle");        // idle | loading | ready | expired
  const [error, setError] = useState("");
  const [hint, setHint] = useState(false);
  const timers = useRef([]);
  // Google bağlı mı (isteğe bağlı ikincil öneri): /api/auth/me; bilinmiyorsa (null) öneri gösterilmez.
  const [google, setGoogle] = useState(null);       // null=bilinmiyor | { email: string|null }
  useEffect(() => {
    if (!isLoggedIn || !token || !GOOGLE_CONFIGURED) return undefined;
    let alive = true;
    fetch("/api/auth/me", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((me) => { if (alive && me && "google_email" in me) setGoogle({ email: me.google_email || null }); })
      .catch(() => {});
    return () => { alive = false; };
  }, [isLoggedIn, token]);
  // 18 yaş onayı uygulama başına bir kez sorulur; yanıt gelmezse (null) kutu yine gösterilir, sunucu kararı verir.
  const [adultKnown, setAdultKnown] = useState(null);
  const [adult, setAdult] = useState(false);
  useEffect(() => {
    setAdultKnown(null); setAdult(false);
    if (!link.ok || !isLoggedIn || !token) return undefined;
    let alive = true;
    fetch(`/api/companion/${encodeURIComponent(link.app)}/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then((res) => (res.ok ? res.json() : null))
      .then((me) => { if (alive) setAdultKnown(me?.adult === true); })
      .catch(() => { if (alive) setAdultKnown(false); });
    return () => { alive = false; };
  }, [link, isLoggedIn, token]);
  const askAdult = adultKnown === false;
  const clearTimers = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  useEffect(() => clearTimers, []);

  // Oturum yoksa: mevcut giriş/kayıt akışına git, bu ekrana (app + challenge ile) geri dön.
  useEffect(() => {
    if (!link.ok || isLoggedIn) return;
    const back = appAuthBackPath(link.app, link.challenge);
    pendingSet(back);                                // şifre sıfırlama e-postası başka sekmede açılırsa da dönülsün
    navigate(`/login?next=${encodeURIComponent(back)}`, { replace: true });
  }, [link, isLoggedIn, navigate]);

  // Uygulama öne geçince sayfa gizlenir: ipucuna gerek kalmaz.
  useEffect(() => {
    const onHide = () => { if (document.hidden) { setHint(false); clearTimers(); } };
    document.addEventListener("visibilitychange", onHide);
    return () => document.removeEventListener("visibilitychange", onHide);
  }, []);

  const authorize = useCallback(async (e) => {
    e?.preventDefault();
    if (!link.ok || (askAdult && !adult)) return;
    clearTimers(); setHint(false); setError(""); setState("loading");
    try {
      const res = await fetch("/api/auth/mobile-code", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ challenge: link.challenge, app: link.app, ...(askAdult ? { adult: true } : {}) }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        if (data?.code === "companion.adult_required") setAdultKnown(false);
        const msg = LINK_CODES.has(data?.code) ? t("appauth.err_link") : errorText(t, data);
        throw new Error(msg || t("appauth.fail"));
      }
      const target = safeDeepLink(data?.deep_link);
      if (!target) throw new Error(t("appauth.fail"));
      pendingClear();
      setState("ready");
      const ttl = Number.isFinite(data.expires_in) && data.expires_in > 0 ? data.expires_in : 300;
      timers.current = [setTimeout(() => setHint(true), HINT_MS), setTimeout(() => { setHint(false); setState("expired"); }, ttl * 1000)];
      window.location.assign(target);
    } catch (err) {
      setState("idle");
      setError(err instanceof TypeError ? t("appauth.network") : err.message);
    }
  }, [link, token, t, askAdult, adult]);

  const otherAccount = () => { pendingSet(appAuthBackPath(link.app, link.challenge)); logout(); };   // oturum kalkınca giriş yönlendirmesi devreye girer

  // Eksik / bozuk bağlantı: oturumdan bağımsız açık mesaj (kod istenmez).
  if (!link.ok) return (
    <>
      <SEO title={t("appauth.bad_title")} description={t("appauth.desc")} path="/app-auth" noindex />
      <AuthLayout title={t("appauth.bad_title")} sub={t("appauth.bad_sub")}
        foot={<Link to="/">{t("appauth.bad_home")}</Link>}>
        <p className="au-hint" role="alert">{t("appauth.bad_note")}</p>
      </AuthLayout>
    </>
  );
  if (!isLoggedIn) return null;                       // giriş ekranına yönlendiriliyor

  const busy = state === "loading";
  const label = busy ? t("appauth.busy") : state === "ready" ? t("appauth.again") : state === "expired" ? t("appauth.new_code") : error ? t("appauth.retry") : t("appauth.continue");
  return (
    <>
      <SEO title={t("appauth.title")} description={t("appauth.desc")} path="/app-auth" noindex />
      <AuthLayout title={t("appauth.title")} sub={t("appauth.sub")}>
        <div className="au-acct" role="group" aria-label={t("appauth.signed_as")}>
          <span className="au-acct-mark" aria-hidden="true">{(user?.username || "?")[0].toUpperCase()}</span>
          <div className="au-acct-who">
            <span className="au-acct-l">{t("appauth.signed_as")}</span>
            <b>@{user?.username}</b>
            {user?.email && <span className="au-acct-mail">{user.email}</span>}
          </div>
        </div>
        <div className="au-status" aria-live="polite">
          {state === "ready" && <p className="au-note" role="status">{t("appauth.opening")}</p>}
          {state === "ready" && hint && <p className="au-hint">{t("appauth.not_opened")}</p>}
          {state === "expired" && <p className="au-note" role="status">{t("appauth.expired")}</p>}
        </div>
        {error && <p className="au-error" role="alert">{error}</p>}
        <form className="au-actions" onSubmit={authorize}>
          {askAdult && (
            <label className="au-check">
              <input type="checkbox" required checked={adult} onChange={(e) => setAdult(e.target.checked)} />
              <span>{t("appauth.adult")}</span>
            </label>
          )}
          <button type="submit" disabled={busy || adultKnown === null} aria-busy={busy} className="pa-btn primary s54 block au-cta">{label}</button>
          {google && (
            <div className="au-gopt">
              {google.email || google.linked ? (
                <p className="au-gopt-done" role="status">{google.email ? t("appauth.google_done", { email: google.email }) : t("appauth.google_done_plain")}</p>
              ) : (
                <>
                  <p className="au-gopt-t">{t("appauth.google_title")}</p>
                  <p className="au-gopt-s">{t("appauth.google_sub")}</p>
                  <GoogleSignIn mode="link" onLinked={(d) => setGoogle({ email: d?.google_email || null, linked: true })} />
                </>
              )}
            </div>
          )}
          <button type="button" onClick={otherAccount} disabled={busy} className="pa-btn outline s54 block">{t("appauth.other")}</button>
        </form>
        <p className="au-fine">{t("appauth.fine")}</p>
      </AuthLayout>
    </>
  );
}
