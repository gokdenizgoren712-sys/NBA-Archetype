import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useLang } from "../contexts/LanguageContext";
import { AD_CHOICES_EVENT, hasAdChoices, openAdChoices } from "../lib/ads";

// 2026-08 (roadmap Faz 2.1): siteye ilk kez eklenen footer — önceden hiç
// yoktu. App.jsx'in sabit-yükseklik (h-screen) kabuğuna, ana içerik satırının
// ALTINA ince bir şerit olarak eklendi; sayfa içeriği kendi içinde kaydırılmaya
// devam ediyor, footer her zaman görünür kalıyor (dashboard-tarzı kabuklarda
// yaygın desen — sayfa altına gömülü bir footer, bu layout'ta hiç görünmezdi).
export default function Footer() {
  const { t, tl } = useLang();
  // Reklam izni sorulan bölgede (AEA/BK/İsviçre) izni geri alma yolu; reklam kapalıyken hiç çizilmez
  const [choices, setChoices] = useState(hasAdChoices);
  useEffect(() => {
    const sync = () => setChoices(hasAdChoices());
    window.addEventListener(AD_CHOICES_EVENT, sync);
    return () => window.removeEventListener(AD_CHOICES_EVENT, sync);
  }, []);
  // Handoff v2: 12px, üstte tek iç çizgi, kutu yok. Kabukta içerik kolonunun
  // altında (kenar çubuğunun yanında), yasal bağlantılar her sayfada erişilir.
  return (
    <footer className="pa-footer">
      <span className="pa-foot-c">© {new Date().getFullYear()} Primary Arch</span>
      <Link to="/privacy-policy">{tl("Privacy")}</Link>
      <Link to="/terms-of-service">{tl("Terms")}</Link>
      <Link to="/community-guidelines"><span className="pa-foot-full">{tl("Community Guidelines")}</span><span className="pa-foot-short">{t("footer.guidelines_short")}</span></Link>
      <Link to="/contact">{tl("Contact")}</Link>
      <Link to="/affiliate-disclosure"><span className="pa-foot-full">{tl("Affiliate Disclosure")}</span><span className="pa-foot-short">{t("footer.affiliate_short")}</span></Link>
      {choices && <button type="button" onClick={openAdChoices}>{t("ads.choices")}</button>}
    </footer>
  );
}
