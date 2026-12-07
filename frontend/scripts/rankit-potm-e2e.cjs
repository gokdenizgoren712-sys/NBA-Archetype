/* POTM seçicisi uçtan uca (web + telefon arayüzü). Gerçek akış: giriş yap, maçı aç,
   puan ver, "PLAYER OF THE MATCH" satırının çıkmasını ve CHOOSE'un oyuncu listelemesini bekle.

   Kullanım (backend + vite çalışırken; yerelde IS_PROD kapalı veritabanı, iki maç tohumlu):
     WEB=http://localhost:5199 MOBILE=http://localhost:5198 API=http://localhost:8010 \
       OUT=/tmp/potm node scripts/rankit-potm-e2e.cjs
   MOBILE: `VITE_RANKIT_MOBILE=true npx vite` ile açılan, APK'nın taşıdığı arayüz.
   Futbol (lineup) maçı "Arsenal", NBA (roster) maçı "Rockets Spurs 2004" ile bulunur. */
const { chromium, devices } = require("playwright");
const fs = require("fs");
const WEB = process.env.WEB || "http://localhost:5199";
const MOBILE = process.env.MOBILE || "http://localhost:5198";
const API = process.env.API || "http://localhost:8010";
const OUT = process.env.OUT || "/tmp/potm";
fs.mkdirSync(OUT, { recursive: true });

async function login() {
  const body = (extra) => ({ method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: "e2e@t.io", password: "secret12", ...extra }) });
  let r = await (await fetch(`${API}/api/auth/register`, body({ username: "e2euser", accept_terms: true }))).json();
  if (!r.token) r = await (await fetch(`${API}/api/auth/login`, body({}))).json();
  return r;
}

async function session(browser, opts, auth) {
  const ctx = await browser.newContext(opts);
  await ctx.addInitScript(([t, u]) => { localStorage.setItem("nba_arch_token", t); localStorage.setItem("nba_arch_user", JSON.stringify(u)); }, [auth.token, auth.user]);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => { throw new Error("page error: " + e.message); });
  return page;
}

async function rateAndOpenPicker(page, tag, expectPlayer) {
  await page.locator('button[aria-label*="stars"]').nth(3).click();
  await page.getByText("PLAYER OF THE MATCH", { exact: false }).first().waitFor({ timeout: 8000 });
  await page.screenshot({ path: `${OUT}/${tag}-rated.png` });
  await page.getByText("CHOOSE", { exact: true }).first().click();
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${OUT}/${tag}-picker.png` });
  // Liste BOŞ olmamalı: en az bir oyuncu satırı (POTM düğmesi). Bilinen oyuncu verilmişse adı da aranır.
  await page.locator('[aria-label^="Player of the Match:"]').first().waitFor({ timeout: 8000 });
  if (expectPlayer) await page.getByText(expectPlayer, { exact: false }).first().waitFor({ timeout: 8000 });
  await page.screenshot({ path: `${OUT}/${tag}-picker.png` });
  console.log(`OK  ${tag}: POTM seçici açıldı, ${expectPlayer ? `"${expectPlayer}" ` : "oyuncu satırları "}listede`);
}

(async () => {
  const auth = await login();
  const browser = await chromium.launch();
  // Web, masaüstü: Inspector > Community
  for (const [tag, q, click, player] of [["web-football", "Arsenal", "2–1", "Saka"], ["web-nba", "Rockets Spurs 2004", "81", "Tracy McGrady"]]) {
    const page = await session(browser, { viewport: { width: 1280, height: 900 } }, auth);
    await page.goto(`${WEB}/rankit/search?q=${encodeURIComponent(q)}`, { waitUntil: "networkidle" });
    await page.locator(`text=${click}`).first().click();
    await rateAndOpenPicker(page, tag, player);
    await page.context().close();
  }
  // Telefon arayüzü (APK'nın paketlediği uygulama), Pixel 7
  for (const [tag, nth, player] of [["phone-football", 0, "Saka"], ["phone-nba", 1, null]]) {
    const page = await session(browser, { ...devices["Pixel 7"] }, auth);
    await page.goto(`${MOBILE}/`, { waitUntil: "networkidle" });
    if (await page.locator("text=SKIP").count()) await page.locator("text=SKIP").first().click();
    await page.locator("text=Discover").first().click();
    await page.screenshot({ path: `${OUT}/${tag}-discover.png` });
    await page.locator("text=FULL TIME").first().waitFor({ timeout: 15000 });
    await page.locator("text=FULL TIME").nth(nth).click();
    await page.waitForTimeout(1200);
    // NBA için tohumlanan T-Mac maçı Discover'da ilk NBA kartı olmayabilir: oyuncu adı yoksa test başarısız olur.
    await rateAndOpenPicker(page, tag, player);
    await page.context().close();
  }
  // Yerel API istek sınırı (429) önceki akışlardan sonra yazmayı keser; pencere dolsun.
  await new Promise((r) => setTimeout(r, Number(process.env.COOLDOWN_MS || 65000)));
  // Web hızlı puanlama (kartın üstünde R): oyuncu seçici yok; "LOG & CHOOSE" kaydedip maç panelini açmalı.
  {
    const page = await session(browser, { viewport: { width: 1280, height: 900 } }, auth);
    await page.goto(`${WEB}/rankit/discover`, { waitUntil: "networkidle" });
    await page.locator("text=2–1").first().waitFor({ timeout: 15000 });
    await page.locator("text=2–1").first().hover();
    await page.keyboard.press("r");
    await page.getByText("QUICK RATE", { exact: true }).waitFor({ timeout: 8000 });
    await page.locator('button[aria-label*="stars"]').nth(3).click();
    await page.screenshot({ path: `${OUT}/web-quick-rate.png` });
    await page.getByText("LOG & CHOOSE", { exact: false }).click();
    await page.getByText("QUICK RATE", { exact: true }).waitFor({ state: "detached", timeout: 10000 });
    await page.getByText("CHOOSE", { exact: true }).first().waitFor({ timeout: 10000 });
    await page.getByText("CHOOSE", { exact: true }).first().click();
    await page.locator('[aria-label^="Player of the Match:"]').first().waitFor({ timeout: 8000 });
    await page.screenshot({ path: `${OUT}/web-quick-rate-picker.png` });
    console.log("OK  web-quick-rate: LOG & CHOOSE → maç paneli → POTM seçici açıldı");
    await page.context().close();
  }
  await browser.close();
})().catch((e) => { console.error("FAIL", e.message); process.exit(1); });
