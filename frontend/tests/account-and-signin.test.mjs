/* Mobil giriş PKCE'si ve hesap silme yolları (güvenlik planı Faz 3).
   PKCE: uygulama doğrulayıcı üretir, siteye yalnız özetini verir; sunucu
   kodu özete bağlar (api/main.py mobile-code / mobile-exchange).
   Hesap silme: Google Play hem uygulama içinden hem web'den ister. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { pkceStart, pkceVerifier, pkceClear, PKCE_KEY, PKCE_TTL_MS } from "../src/rankit/pkce.js";

const here = dirname(fileURLToPath(import.meta.url));
const src = (...p) => readFileSync(join(here, "..", "src", ...p), "utf8");

function memoryStorage() {
  const m = new Map();
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) };
}

test("PKCE: özet = base64url(SHA-256(doğrulayıcı)), sunucunun beklediği 43 karakter", async () => {
  const storage = memoryStorage();
  const { verifier, challenge } = await pkceStart({ storage, now: 1000 });
  assert.match(verifier, /^[A-Za-z0-9_-]{43}$/);
  assert.match(challenge, /^[A-Za-z0-9_-]{43}$/);
  assert.equal(challenge, createHash("sha256").update(verifier).digest("base64url"));
});

test("PKCE: bekleyen doğrulayıcı yeniden kullanılır, süresi dolunca yenilenir, takastan sonra silinir", async () => {
  const storage = memoryStorage();
  const a = await pkceStart({ storage, now: 1000 });
  const b = await pkceStart({ storage, now: 1000 + 60_000 });       // iki kez dokunma
  assert.equal(a.verifier, b.verifier);
  assert.equal(pkceVerifier({ storage, now: 1000 + 60_000 }), a.verifier);
  assert.equal(pkceVerifier({ storage, now: 1000 + PKCE_TTL_MS + 1 }), null);
  const c = await pkceStart({ storage, now: 1000 + PKCE_TTL_MS + 1 });
  assert.notEqual(c.verifier, a.verifier);
  pkceClear({ storage });
  assert.equal(storage.getItem(PKCE_KEY), null);
});

test("PKCE: kripto yoksa eski akışa düşer (null), bozuk kayıt yenisiyle değişir", async () => {
  assert.equal(await pkceStart({ storage: memoryStorage(), cryptoImpl: null }), null);
  assert.equal(await pkceStart({ storage: memoryStorage(), cryptoImpl: {} }), null);
  const storage = memoryStorage();
  storage.setItem(PKCE_KEY, "{bozuk");
  assert.match((await pkceStart({ storage, now: 5 })).verifier, /^[A-Za-z0-9_-]{43}$/);
});

test("uygulama akışı özeti gönderiyor, takasta doğrulayıcıyı veriyor; site özeti koda bağlıyor", () => {
  const app = src("rankit", "RankItMobileApp.jsx");
  assert.match(app, /rankitMobileExchange\(code, pkceVerifier\(\)\)/);
  assert.match(app, /\/rankit\/mobile-auth\?challenge=\$\{pkce\.challenge\}/);
  const page = src("pages", "RankItMobileAuth.jsx");
  assert.match(page, /body: JSON\.stringify\(challenge \? \{ challenge \} : \{\}\)/);
  assert.match(page, /\^\[A-Za-z0-9_-\]\{43\}\$/);
});

test("hesap silme: web sayfası, profil bağlantısı ve uygulama içi yol var", () => {
  assert.match(src("App.jsx"), /path="\/account\/delete"\s+element=\{<AccountDelete \/>\}/);
  assert.match(src("pages", "Settings.jsx"), /navigate\("\/account\/delete"\)/);   // v3: silme girişi Settings › Data & privacy
  assert.match(src("rankit", "web", "SettingsPanel.jsx"), /to="\/account\/delete"/);
  const settings = src("rankit", "redesign", "Settings.jsx");
  assert.match(settings, /\{onAccountDeleted && <DeleteAccount onDeleted=\{onAccountDeleted\}\/>\}/);
  assert.match(src("rankit", "RankItMobileApp.jsx"), /onAccountDeleted=\{user \? logout : undefined\}/);
  assert.match(src("rankit", "rankitApi.js"), /\/api\/account\/delete/);
});

test("/app-auth: bozuk bağlantı reddi, güvenli deep_link, bekleyen yol (RankIt yolu ayrı)", async () => {
  const { parseAppAuth, appAuthBackPath, safeDeepLink, pendingSet, pendingTake } = await import("../src/lib/appAuth.js");
  const ch = "A".repeat(43);
  assert.deepEqual(parseAppAuth(`?app=notes&challenge=${ch}`), { ok: true, app: "notes", challenge: ch });
  for (const bad of ["", `?challenge=${ch}`, "?app=notes", `?app=Not Ok&challenge=${ch}`, `?app=notes&challenge=${"A".repeat(42)}`, `?app=1x&challenge=${ch}`, `?app=notes&challenge=${ch}!`]) assert.equal(parseAppAuth(bad).ok, false, bad);
  assert.equal(parseAppAuth(`?app=NOTES&challenge=${ch}`).app, "notes");
  assert.equal(appAuthBackPath("notes", ch), `/app-auth?app=notes&challenge=${ch}`);
  assert.equal(safeDeepLink("notes://auth?code=abcdefghijklmnop_-1234"), "notes://auth?code=abcdefghijklmnop_-1234");
  for (const bad of ["https://auth?code=abcdefghijklmnop12", "javascript://auth?code=abcdefghijklmnop12", "notes://evil?code=abcdefghijklmnop12", "notes://auth?code=short", "notes://auth?code=abcdefghijklmnop12&x=1", "notes://auth?code=abc defghijklmnop12", null, 5]) assert.equal(safeDeepLink(bad), null, String(bad));
  const mem = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) }; };
  const st = mem(); pendingSet(appAuthBackPath("notes", ch), st, 1000);
  assert.equal(pendingTake(st, 2000), appAuthBackPath("notes", ch));
  assert.equal(pendingTake(st, 2000), null);                                      // bir kez
  pendingSet(appAuthBackPath("notes", ch), st, 1000); assert.equal(pendingTake(st, 1000 + 61 * 60 * 1000), null);   // süre doldu
  pendingSet("//evil.com/app-auth?app=notes&challenge=" + ch, st, 1000); assert.equal(pendingTake(st, 1500), null);
  pendingSet("/profile", st, 1000); assert.equal(pendingTake(st, 1500), null);
  const rk = src("pages", "RankItMobileAuth.jsx");                                // RankIt yolu dokunulmadı
  assert.match(rk, /\/rankit\/mobile-auth/);
  assert.doesNotMatch(rk, /app-auth|appAuth/);
  const page = src("pages", "AppAuth.jsx");
  assert.match(page, /onSubmit=\{authorize\}/); assert.match(page, /askAdult && !adult/);   // kod yalnız düğmeyle
  assert.doesNotMatch(page, /useEffect\([^)]*authorize/);
  assert.match(src("App.jsx"), /path="\/app-auth"\s+element=\{<AppAuth \/>\}/);
});

// Google bağlama: şifre adımı + google_email gösterimi + /app-auth ikincil öneri (sunucu sözleşmesi a42fbc0)
test("Google bağlama arayüzü: password_required adımı, google_email, /app-auth önerisi", async () => {
  const fs = await import("node:fs");
  const read = (p) => fs.readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
  const g = read("components/GoogleSignIn.jsx");
  assert.match(g, /account\.password_required/);
  assert.match(g, /password: pw/);
  assert.match(read("pages/Settings.jsx"), /google_email/);
  const a = read("pages/AppAuth.jsx");
  assert.match(a, /mode="link"/);
  assert.match(a, /appauth\.google_title/);
  // /rankit/mobile-auth akışına dokunulmadı: orada Google bağlama önerisi yok
  assert.doesNotMatch(read("rankit/web/SettingsPanel.jsx"), /GoogleSignIn/);
});
