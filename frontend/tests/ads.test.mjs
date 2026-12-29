// Site reklamı: varsayılan kapalı, yalnız izinli sayfalarda; index.html eski adresi göstermez.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { ADS_ENABLED, validClient, validSlot } from "../src/lib/ads.js";

const ROOT = path.resolve(import.meta.dirname, "..");
const SRC = path.join(ROOT, "src");
const files = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((f) => (f.isDirectory() ? files(path.join(d, f.name)) : [path.join(d, f.name)]));

test("kimlik yokken reklam kapalı, bozuk kimlik açmaz", () => {
  assert.equal(ADS_ENABLED, false);
  assert.ok(validClient("ca-pub-1234567890123456") && validSlot("1234567890"));
  for (const v of ["", undefined, "pub-1234567890123456", "ca-pub-12\"><script>"]) assert.equal(validClient(v), false);
});

test("reklam alanı yalnız okunacak sayfalarda", () => {
  const users = files(SRC).filter((f) => /\.jsx?$/.test(f) && /ads\/AdSlot"/.test(fs.readFileSync(f, "utf8"))).map((f) => path.relative(SRC, f)).sort();
  assert.deepEqual(users, ["pages/About.jsx", "pages/BlogPost.jsx", "pages/Glossary.jsx", "pages/PlayerProfile.jsx"]);
});

test("index.html: sabit canonical ve eski onrender adresi yok", () => {
  const html = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");
  assert.doesNotMatch(html, /rel="canonical"|onrender/);
  assert.match(html, /og:image"\s+content="https:\/\/primaryarch\.net\/og-image\.png"/);
});
