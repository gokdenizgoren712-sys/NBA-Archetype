// design/og-image.html -> public/og-image.png (1200x630). Çalıştır: node scripts/build-og-image.mjs
// Playwright kurulu olmalı (NODE_PATH=$(npm root -g) ile global de olur).
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
await page.goto("file://" + path.join(root, "design/og-image.html"));
await page.evaluate(() => document.fonts.ready);
await page.screenshot({ path: path.join(root, "public/og-image.png") });
await browser.close();
