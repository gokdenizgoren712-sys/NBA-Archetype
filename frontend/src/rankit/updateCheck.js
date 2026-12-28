/* Uygulama içi "yeni sürüm var" denetimi (yalnız sideload kanalı; mağaza
   sürümünde güncelleme mağazanın işi, bkz. channel.js).

   Neden: arayüz APK'nın İÇİNDE paketli. Sitedeki bir düzeltme (ör. POTM seçicisi)
   telefona ancak yeni APK kurulunca gider; kullanıcı sürümün çıktığını bilmiyordu —
   yalnız Ayarlar'da gizli bir "Update RankIt" satırı vardı. */

/* Kurulu sürüm kodu (Android versionCode, `App.getInfo().build`) en son yayından
   küçükse güncelleme vardır. Sayı okunamazsa SUSAR: yanlış alarm vermektense
   hiç göstermemek. */
export function updateAvailable(installedBuild, release) {
  const installed = Number.parseInt(installedBuild, 10);
  const latest = Number(release?.version_code);
  if (!Number.isFinite(installed) || !Number.isFinite(latest)) return null;
  return latest > installed ? { versionName: release.version_name, versionCode: latest } : null;
}

export const DISMISS_KEY = "rankit_update_dismissed";

export async function checkForUpdate({ getInfo, fetchLatest, dismissed = 0 }) {
  try {
    const info = await getInfo();
    const found = updateAvailable(info?.build, await fetchLatest());
    return found && found.versionCode > Number(dismissed || 0) ? found : null;
  } catch {
    return null;
  }
}
