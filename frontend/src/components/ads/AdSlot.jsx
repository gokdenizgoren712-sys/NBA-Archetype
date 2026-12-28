import { useEffect, useRef, useState } from "react";
import { ADS_CLIENT, ADS_ENABLED, ADS_SLOT, loadAds } from "../../lib/ads";
import { useLang } from "../../contexts/LanguageContext";
import "./ads.css";

// Sayfa sonu reklam alanı. İçerik YÜKLENDİKTEN sonra çizilmeli (boş/hata ekranında reklam Google kuralına aykırı).
// Kullanan yer `key` ile içeriği verir: yeni yazı/oyuncuda alan baştan kurulur. Engellenirse ya da reklam gelmezse kapanır.
function Slot() {
  const { t } = useLang();
  const box = useRef(null);
  const [near, setNear] = useState(false);
  const [gone, setGone] = useState(false);

  // Ekrana yaklaşmadan Google'a istek gitmesin. Sayfalar kendi içinde kayar: 400px payı ancak o kaydırıcı kök verilirse işler
  useEffect(() => {
    let root = box.current.parentElement;
    while (root && !/auto|scroll/.test(getComputedStyle(root).overflowY)) root = root.parentElement;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setNear(true); io.disconnect(); } }, { root, rootMargin: "400px 0px" });
    io.observe(box.current);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!near) return undefined;
    let live = true;
    const ins = box.current?.querySelector("ins");
    const mo = new MutationObserver(() => { if (ins.dataset.adStatus === "unfilled") setGone(true); });
    if (ins) mo.observe(ins, { attributes: true, attributeFilter: ["data-ad-status"] });
    loadAds().then(() => {
      if (!live || !ins || ins.dataset.adsbygoogleStatus) return;
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    }).catch(() => live && setGone(true));
    return () => { live = false; mo.disconnect(); };
  }, [near]);

  if (gone) return null;
  return (
    <aside className="pa-ad" ref={box} aria-label={t("ads.label")}>
      <span>{t("ads.label")}</span>
      <ins className="adsbygoogle" data-ad-client={ADS_CLIENT} data-ad-slot={ADS_SLOT} data-ad-format="auto" data-full-width-responsive="false"
        data-adtest={import.meta.env.DEV ? "on" : undefined} />
    </aside>
  );
}

export default function AdSlot() {
  return ADS_ENABLED ? <Slot /> : null;
}
