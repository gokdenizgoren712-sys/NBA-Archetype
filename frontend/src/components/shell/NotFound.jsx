import { useNavigate } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import { Button } from "../ui";
import { useLang } from "../../contexts/LanguageContext";

// 404: v3 düz panel, ama metin ve düğme sırası eski "Airball" sürümü (kullanıcı kararı, QA 1.2).
export default function NotFound() {
  const navigate = useNavigate();
  const { t } = useLang();
  return (
    <div className="pa-sys-center">
      <SEO title={t("notfound.title")} description={t("notfound.desc")} path="/404" noindex />
      <div className="pa-sys">
        <p className="pa-eyebrow">{t("notfound.eyebrow")}</p>
        <h1 className="pa-sys-title">{t("notfound.headline")}</h1>
        <p className="pa-sys-body">{t("notfound.body")}</p>
        <div className="pa-sys-actions">
          <Button variant="outline" onClick={() => navigate("/basketball/players")}>{t("notfound.search_players")}</Button>
          <Button variant="primary" onClick={() => navigate("/")}>{t("notfound.go_home")}</Button>
        </div>
      </div>
    </div>
  );
}
