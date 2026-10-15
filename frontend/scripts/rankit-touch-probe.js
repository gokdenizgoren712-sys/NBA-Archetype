/* RankIt v3 Faz 2 kabul betiği — telefonda 44px'in altındaki etkileşimli öğeler.
 *
 * Kullanım: uygulamayı 375x812'de aç (/rankit/app), tarayıcı konsoluna bu
 * dosyanın içeriğini yapıştır, sonra `rankitTouchProbe()` çağır. Ekranı
 * kaydırıp tekrar çağırarak her ekranı gez.
 *
 * Ölçüt GÖRÜNÜR boyut değil DOKUNMA alanı: öğenin merkezinden 20.5px sağ, sol,
 * üst ve alt noktalar `elementFromPoint` ile yoklanır; dördü de öğeye (ya da
 * içindeki bir öğeye) düşüyorsa alan ≥44px sayılır. Böylece ::after ile
 * genişletilmiş hedefler doğru, üstüne binen komşular yanlış sayılır. Ekran
 * kenarındaki noktalar atlanır. MatchCard içi ayrı işaretlenir (dondurulmuş).
 * Beklenen sonuç: boş liste (durum etiketleri — FULL TIME, LIVE, PLAYED —
 * etkileşimli olmadığı için zaten listeye girmez). */
function rankitTouchProbe(scope = ".rankit-app") {
  const root = document.querySelector(scope) || document;
  const sel = "button, a[href], [role=button], [role=tab], [role=switch], input:not([type=hidden]), select, summary, label[for]";
  const out = [];
  for (const el of root.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
    if (getComputedStyle(el).visibility === "hidden" || el.closest("[hidden],[inert],[aria-hidden=true]")) continue;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const top = document.elementFromPoint(cx, cy);
    if (!top || !(el === top || el.contains(top) || top.contains(el))) continue; // başka katmanın altında
    const pts = [[cx - 20.5, cy], [cx + 20.5, cy], [cx, cy - 20.5], [cx, cy + 20.5]];
    const ok = pts.every(([x, y]) => {
      if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return true;
      const h = document.elementFromPoint(x, y);
      return h && (h === el || el.contains(h));
    });
    if (!ok) out.push({
      card: !!el.closest("[data-match-card]"),
      cls: String(el.className || "").split(" ")[0],
      label: (el.getAttribute("aria-label") || el.textContent || el.tagName).trim().replace(/\s+/g, " ").slice(0, 40),
      size: `${Math.round(r.width)}x${Math.round(r.height)}`,
    });
  }
  return out;
}
