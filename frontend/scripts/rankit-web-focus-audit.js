/* RankIt v3 Faz 4 kabul betiği — web (masaüstü) odak halkası + 36px tıklama alanı.
 *
 * Kullanım: siteyi 1440x900'de aç (/rankit/...), bir kez klavyede bir tuşa bas
 * (Shift yeter — tarayıcı programatik odağa da :focus-visible versin), sonra bu
 * dosyanın içeriğini konsola yapıştırıp `rankitWebAudit()` çağır. Sayfa
 * yenilenirse tuşa yeniden bas; uygulama içi gezinmede gerek yok.
 *
 * 1) Odak: her klavyeyle ulaşılabilir kontrol (tabindex=-1 hariç — roving
 *    sekmeler ok tuşuyla tabindex 0 alır) odaklanır; kendisinde ya da
 *    :focus-within olan bir atasında 2px+ altın (#ffb11b) outline aranır.
 * 2) Boyut: merkezden ±17.5px dört nokta `elementFromPoint` ile yoklanır; dördü
 *    de kontrole düşüyorsa tıklama alanı ≥36px sayılır (::before ile açılmış
 *    alanlar doğru, üstüne binen komşular yanlış sayılır).
 * Beklenen sonuç: iki liste de boş. Etiket satırının içindeki onay kutuları
 * (riw-set-row, 60px) bilerek listede kalır: tıklama alanı satırın tamamı. */
// eslint-disable-next-line no-unused-vars -- konsola yapıştırılıp elle çağrılır
function rankitWebAudit(scope = ".riw") {
  const root = document.querySelector(scope) || document.body;
  const sel = 'button, a[href], [role=button], [role=tab], [role=switch], [role=radio], [role=checkbox], [role=option], input:not([type=hidden]), select, textarea, summary, [tabindex]:not([tabindex="-1"])';
  const els = [...root.querySelectorAll(sel)].filter((e) => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !e.disabled && e.getAttribute("tabindex") !== "-1"
      && !e.closest("[aria-hidden=true],[inert]") && getComputedStyle(e).visibility !== "hidden";
  });
  const gold = (c) => /rgb\(255, 177, 27/.test(c);
  const label = (e) => (e.getAttribute("aria-label") || e.textContent || e.placeholder || e.tagName).trim().replace(/\s+/g, " ").slice(0, 32);
  const noRing = [];
  const small = [];
  for (const e of els) {
    e.scrollIntoView({ block: "center" });
    e.focus({ focusVisible: true });
    if (document.activeElement !== e) continue;
    const cs = getComputedStyle(e);
    let ok = cs.outlineStyle !== "none" && (parseFloat(cs.outlineWidth) || 0) >= 2 && gold(cs.outlineColor);
    for (let a = e.parentElement; !ok && a && a !== document.body; a = a.parentElement) {
      const ac = getComputedStyle(a);
      if (ac.outlineStyle !== "none" && gold(ac.outlineColor) && a.matches(":focus-within")) ok = true;
    }
    if (!ok) noRing.push({ label: label(e), outline: `${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor}` });
    const r = e.getBoundingClientRect();
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const top = document.elementFromPoint(cx, cy);
    if (!top || !(top === e || e.contains(top))) continue; // başka katmanın altında
    const pts = [[cx - 17.5, cy], [cx + 17.5, cy], [cx, cy - 17.5], [cx, cy + 17.5]];
    const hit = pts.every(([x, y]) => {
      if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return true;
      const h = document.elementFromPoint(x, y);
      return h && (h === e || e.contains(h));
    });
    if (!hit) small.push({ label: label(e), size: `${Math.round(r.width)}x${Math.round(r.height)}` });
  }
  document.activeElement?.blur?.();
  scrollTo(0, 0);
  return { path: location.pathname + location.search, controls: els.length, noRing, small };
}
