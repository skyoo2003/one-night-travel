// Draw the preview images: og.png for the first screen and og/{plan}.png for each plan.
// Needs Playwright with WebKit, installed outside this repository: PLAYWRIGHT_DIR=/path/to/project node scripts/build_og.mjs
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { webkit } = createRequire(path.resolve(process.env.PLAYWRIGHT_DIR ?? ".", "x.js"))("playwright");
const root = path.resolve(import.meta.dirname, "..");
const { plans, repeated } = JSON.parse(fs.readFileSync(path.join(root, "data/plans.json")));
const region = (id) => fs.readFileSync(path.join(root, `${id}.html`), "utf8").match(/id="plan-title".*?<strong>(.*?)<\/strong>/)[1];

const picture = (plan) => `<!doctype html><html lang="ko"><meta charset="utf-8">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<style>
* { box-sizing: border-box; margin: 0; }
body { width: 1200px; height: 630px; padding: 34px 52px; background: #121416; color: #fff; font-family: "Pretendard Variable"; word-break: keep-all; letter-spacing: -.02em; }
h1 { font-size: 134px; font-weight: 900; line-height: 1.1; white-space: nowrap; }
h1 span { color: #ffd400; }
main { display: grid; grid-template-columns: 1fr 390px; gap: 44px; align-items: start; margin-top: 18px; }
.sign, .exit { border-radius: 16px; padding: 22px 28px; }
.sign { background: #00593d; border: 4px solid #fff; outline: 6px solid #00593d; font-size: 27px; font-weight: 700; line-height: 1.55; }
s { color: #cfe6dc; text-decoration: line-through 4px #ffd400; margin-right: 16px; white-space: nowrap; }
.exit { background: #ffd400; color: #121416; border: 4px solid #121416; outline: 6px solid #ffd400; min-height: 330px; font-size: 27px; font-weight: 700; line-height: 1.35; }
.exit b { display: block; font-size: 74px; font-weight: 900; line-height: 1.15; }
.exit strong { display: block; margin: 12px 0 8px; font-size: 33px; font-weight: 800; }
</style>
<h1>뻔한 데 말고, <span>하룻밤</span></h1>
<main><div class="sign"><p>↑ AI가 4주 내내 추천한 곳</p><p>${repeated.slice(0, 11).map((r) => `<s>${r.name}</s>`).join(" ")}</p><p>출처: GenRank.com</p></div>
<div class="exit"><b>${region(plan.id)}</b><strong>${plan.main.name}</strong><p>다음 날 ${plan.day2.name}</p></div></main></html>`;

const browser = await webkit.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
fs.mkdirSync(path.join(root, "og"), { recursive: true });
for (const [file, plan] of [["og.png", plans[0]], ...plans.map((plan) => [`og/${plan.id}.png`, plan])]) {
  await page.setContent(picture(plan), { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(root, file) });
}
await browser.close();
