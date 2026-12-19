import { useState } from "react";
import { Link } from "react-router-dom";
import { SEO } from "../../hooks/useSEO";
import { LEGAL_NAV } from "./LegalPageLayout";
import { useLang } from "../../contexts/LanguageContext";
import { TR_NOTE } from "./legalTr";
import "./legal.css";

// ── İletişim (handoff 18c) ──────────────────────────────────────────────────
// Sunucuda iletişim ucu YOK — form bir şey "gönderiyormuş" gibi yapmıyor:
// konu + başlık + mesaj, kullanıcının e-posta uygulamasında hazır bir e-posta
// açıyor ve bunu açıkça söylüyor. Feragatname ve veri kaynakları metni
// (taslak, hukuki inceleme bekliyor) sol sütunda korunuyor.

const EMAIL = "info@primaryarch.net";
// Konu etiketi e-postanın başlığına İngilizce gider (gelen kutusunda ayıklamak için); ekranda çevrilir.
const TOPICS = [["Wrong stat", "lg.ct.topic_wrong"], ["Missing player", "lg.ct.topic_missing"], ["Game bug", "lg.ct.topic_bug"], ["Something else", "lg.ct.topic_other"]];

export default function ContactDisclaimer() {
  const { t, lang } = useLang();
  const [topic, setTopic] = useState(TOPICS[0][0]);
  const [subject, setSubject] = useState("");
  const [msg, setMsg] = useState("");

  const href = `mailto:${EMAIL}?subject=${encodeURIComponent(`[${topic}] ${subject}`.trim())}&body=${encodeURIComponent(msg)}`;

  return (
    <div className="ct-page">
      <SEO title={t("lg.contact.title")} description={t("lg.contact.desc")} path="/contact" noindex />
      <div className="ct-grid">
        <div className="ct-left">
          <p className="pa-eyebrow">{t("lg.ct.eyebrow")}</p>
          <h1>{t("lg.ct.h1")}</h1>
          {lang === "tr" && <p className="lg-trnote"><em>{TR_NOTE}</em></p>}
          <p className="ct-sub">{t("lg.ct.sub")}</p>
          <div className="ct-info">
            <div><span>{t("lg.ct.email")}</span><a href={`mailto:${EMAIL}`}>{EMAIL}</a></div>
            <div><span>X (Twitter)</span><a href="https://x.com/primary_arch" target="_blank" rel="noopener noreferrer">@primary_arch</a></div>
            <div><span>Instagram</span><a href="https://www.instagram.com/primary_arch" target="_blank" rel="noopener noreferrer">@primary_arch</a></div>
          </div>

          <div className="ct-legal">
            <p className="lg-draft"><b>{t("lg.ct.draft_b")}</b>{t("lg.ct.draft_t")}</p>
            <h2>{t("lg.ct.disc_h")}</h2>
            <p>{t("lg.ct.disc_1")}</p>
            <p>{t("lg.ct.disc_2")}</p>
            <h2>{t("lg.ct.src_h")}</h2>
            <p>{t("lg.ct.src_t")}</p>
          </div>

          <nav className="ct-links" aria-label={t("lg.aria")}>
            {LEGAL_NAV.map(n => <Link key={n.to} to={n.to} className={n.to === "/contact" ? "on" : ""}>{t(n.key)}</Link>)}
          </nav>
        </div>

        <form className="ct-form" onSubmit={e => { e.preventDefault(); window.location.href = href; }}>
          <span className="lbl">{t("lg.ct.topic")}</span>
          <div className="ct-topics" role="radiogroup" aria-label={t("lg.ct.topic")}>
            {TOPICS.map(([v, k]) => (
              <button type="button" key={v} role="radio" aria-checked={topic === v} className={topic === v ? "on" : ""} onClick={() => setTopic(v)}>{t(k)}</button>
            ))}
          </div>
          <label className="ct-field">
            <span>{t("lg.ct.subject")}</span>
            <input value={subject} onChange={e => setSubject(e.target.value)} placeholder={topic === "Wrong stat" ? t("lg.ct.subject_ph_wrong") : t("lg.ct.subject_ph")} />
          </label>
          <label className="ct-field">
            <span>{t("lg.ct.message")}</span>
            <textarea value={msg} onChange={e => setMsg(e.target.value)} rows={6}
              placeholder={t("lg.ct.message_ph")} />
          </label>
          <div className="ct-send">
            <span>{t("lg.ct.send_note")}</span>
            <button type="submit" className="pa-btn primary s48" disabled={!msg.trim()}>{t("lg.ct.send")}</button>
          </div>
        </form>
      </div>
    </div>
  );
}
