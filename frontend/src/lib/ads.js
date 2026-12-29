// Site reklamı (Google AdSense) — VARSAYILAN KAPALI. Yalnız derlemede VITE_ADSENSE_CLIENT (ca-pub-…) ve
// VITE_ADSENSE_SLOT doluysa açılır; boşken Google'a tek istek bile gitmez.
// Kurallar: reklam yalnız okunacak içeriği olan sayfaların SONUNDA (blog yazısı, oyuncu profili, sözlük, hakkında).
// Oyunlar, giriş, yönetim, yasal sayfalar, RankIt ve mobil paketlerde YOK. AdSense panelinde "Auto ads" KAPALI kalmalı:
// site tek sayfa olduğundan bir kez yüklenen betik oyun sayfasında da çalışır, otomatik reklam oraya da düşer.
const NATIVE = import.meta.env?.VITE_RANKIT_MOBILE === "true";

export const validClient = (v) => /^ca-pub-\d{10,20}$/.test(v || "");
export const validSlot = (v) => /^\d{6,16}$/.test(v || "");

export const ADS_CLIENT = import.meta.env?.VITE_ADSENSE_CLIENT || "";
export const ADS_SLOT = import.meta.env?.VITE_ADSENSE_SLOT || "";
export const ADS_ENABLED = !NATIVE && validClient(ADS_CLIENT) && validSlot(ADS_SLOT);

const SCRIPT = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js";
const REGION_KEY = "pa_ad_choices";   // "1" = Google izin penceresi bu ziyaretçiye uygulanıyor (AEA/BK/İsviçre)
export const AD_CHOICES_EVENT = "pa-ad-choices";

const queue = (cb) => {
  window.googlefc = window.googlefc || {};
  window.googlefc.callbackQueue = window.googlefc.callbackQueue || [];
  window.googlefc.callbackQueue.push(cb);
};

let loading = null;
export function loadAds() {
  if (!ADS_ENABLED) return Promise.reject(new Error("ads off"));
  loading ??= new Promise((resolve, reject) => {
    // İzin penceresinin geçerli olduğu bölgede alt bilgide "Ad choices" çıksın (izin geri alınabilmeli)
    queue({ CONSENT_API_READY: () => {
      window.__tcfapi?.("addEventListener", 2, (d, ok) => {
        if (!ok || typeof d?.gdprApplies !== "boolean") return;
        try { d.gdprApplies ? localStorage.setItem(REGION_KEY, "1") : localStorage.removeItem(REGION_KEY); } catch { /* depolama kapalı */ }
        window.dispatchEvent(new Event(AD_CHOICES_EVENT));
      });
    } });
    const s = document.createElement("script");
    s.async = true;
    s.crossOrigin = "anonymous";
    s.src = `${SCRIPT}?client=${ADS_CLIENT}`;
    s.onload = () => resolve();
    s.onerror = () => { loading = null; s.remove(); reject(new Error("ads blocked")); };
    document.head.appendChild(s);
  });
  return loading;
}

export const hasAdChoices = () => {
  if (!ADS_ENABLED) return false;
  try { return localStorage.getItem(REGION_KEY) === "1"; } catch { return false; }
};

// Google'ın izin penceresini yeniden açar (verilen izni sıfırlar)
export function openAdChoices() {
  loadAds().then(() => queue({ CONSENT_API_READY: () => window.googlefc.showRevocationMessage?.() })).catch(() => {});
}
