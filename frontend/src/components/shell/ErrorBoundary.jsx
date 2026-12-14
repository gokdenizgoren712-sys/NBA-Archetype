import { Component } from "react";
import { Button } from "../ui";
import { useLang } from "../../contexts/LanguageContext";

// 500 sınırı (v3 Account Y7): route çıktısını sarar. Sayfa ağacında fırlayan hata kabuğu (kenar çubuğu,
// başlık) ayakta tutar, yalnız içerik alanında bu sayfa görünür. Başarısız lazy chunk için ayrı mesaj ve
// yeniden yükle düğmesi. `ref` satırı yalnız hatanın üzerinde bir istek kimliği varsa yazılır (uydurmuyoruz).

export const isChunkError = (err) =>
  /Loading chunk|dynamically imported module|Importing a module script failed|ChunkLoadError/i.test(String(err?.message || err || ""));

export function ServerErrorPage({ error, onRetry, onHome }) {
  const { t, fmtDate } = useLang();
  const chunk = isChunkError(error);
  const at = fmtDate(new Date(), { hour: "2-digit", minute: "2-digit", hour12: false });
  const ref = error?.requestId || error?.ref;
  return (
    <div className="pa-sys-center left">
      <div className="pa-sys bare" role="alert">
        <p className="pa-eyebrow">{chunk ? t("error.chunk_eyebrow") : t("error.server_eyebrow")}</p>
        <p className="pa-error-code">{chunk ? "NEW" : "500"}</p>
        <h1 className="pa-sys-title">{chunk ? t("error.chunk_title") : t("error.server_title")}</h1>
        <p className="pa-sys-body">
          {chunk ? t("error.chunk_body") : t("error.server_body")}
        </p>
        <div className="pa-sys-actions">
          <Button variant="primary" onClick={chunk ? () => window.location.reload() : onRetry}>{chunk ? t("error.reload") : t("error.try_again")}</Button>
          {!chunk && <Button variant="outline" onClick={onHome}>{t("error.go_home")}</Button>}
        </div>
        <p className="pa-eyebrow">{chunk ? "" : ref ? t("error.footer_ref", { time: at, ref: String(ref).toUpperCase() }) : t("error.footer", { time: at })}</p>
      </div>
    </div>
  );
}

export default class ErrorBoundary extends Component {
  state = { error: null, key: this.props.resetKey };
  static getDerivedStateFromError(error) { return { error }; }
  static getDerivedStateFromProps(props, state) {
    // Başka sayfaya gidilince hata temizlenir.
    return props.resetKey !== state.key ? { error: null, key: props.resetKey } : null;
  }
  componentDidCatch(error, info) { console.error("Route error:", error, info?.componentStack); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <ServerErrorPage error={this.state.error}
        onRetry={() => this.setState({ error: null })}
        onHome={() => { this.setState({ error: null }); window.location.assign("/"); }} />
    );
  }
}
