import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { SEO } from "../hooks/useSEO";
import { Button } from "../components/ui";
import { useLang } from "../contexts/LanguageContext";
import "./rankit-public.css";
import { errorText } from "../i18n/apiError";

// /confirm-email?token=... (B1): e-posta değişikliğini onaylar, oturum gerekmez, jeton tek kullanımlık (24 saat).
export default function ConfirmEmail() {
  const [params] = useSearchParams();
  const { t } = useLang();
  const token = params.get("token") || "";
  const [state, setState] = useState(token ? "working" : "bad");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!token) return;
    fetch("/api/account/confirm-email", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }) })
      .then(async (r) => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(errorText(t, d) || t("auth.confirm.fail")); setState("done"); })
      .catch((e) => { setMsg(e.message); setState("bad"); });
    // Dil değişince jeton yeniden gönderilmesin (tek kullanımlık): bağımlılık yalnız token.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  return (
    <div className="rp-page">
      <SEO title={t("auth.confirm.title")} description={t("auth.confirm.desc")} path="/confirm-email" noindex />
      <div className="rp-wrap">
        <section className="rp-card">
          <p className="pa-eyebrow">{t("auth.confirm.eyebrow")}</p>
          {state === "working" && <><h1 className="rp-h1">{t("auth.confirm.working")}</h1><p className="rp-copy" role="status">{t("auth.confirm.moment")}</p></>}
          {state === "done" && <><h1 className="rp-h1">{t("auth.confirm.done_title")}</h1><p className="rp-copy">{t("auth.confirm.done_body")}</p><Button as={Link} to="/settings" variant="primary" size={48}>{t("auth.confirm.back")}</Button></>}
          {state === "bad" && <><h1 className="rp-h1">{t("auth.confirm.bad_title")}</h1><p className="rp-copy">{(msg || t("auth.confirm.bad_default")).replace(/[.]?$/, ".")} {t("auth.confirm.bad_suffix")}</p><Button as={Link} to="/settings" variant="outline" size={48}>{t("auth.confirm.open")}</Button></>}
        </section>
      </div>
    </div>
  );
}
