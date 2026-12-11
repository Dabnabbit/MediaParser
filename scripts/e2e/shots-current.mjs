// Screenshots of the app as it is today, at the size of the design boards (1280x800, dark):
// grid in the duplicates stage, viewer on a duplicate group, viewer choosing a date.
import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const URL0 = process.env.E2E_URL || 'http://127.0.0.1:5057';
const out = process.env.E2E_OUT || 'e2e-out/shots'; fs.mkdirSync(out, { recursive: true });
const S = process.env.E2E_SAMPLES || 'tests/e2e-samples';
const theme = process.env.E2E_THEME || 'dark';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.addInitScript(t => localStorage.setItem('theme-preference', t), theme);
const errors = [];
page.on('pageerror', e => errors.push(String(e).slice(0, 200)));
await page.goto(URL0 + '/');
const files = fs.readdirSync(S).map(n => ({ name: n, mimeType: n.endsWith('.txt') ? 'text/plain' : 'image/jpeg', buffer: fs.readFileSync(`${S}/${n}`) }));
await page.setInputFiles('#file-input', files);
await page.waitForSelector('#workflow-track[data-state="review"]', { timeout: 90000 });
await page.waitForTimeout(3000);
await page.screenshot({ path: `${out}/current-grid.png` });
await page.dblclick('#unified-grid .thumbnail');
await page.waitForTimeout(2500);
await page.screenshot({ path: `${out}/current-viewer-dupes.png` });
await page.keyboard.press('Escape');
await page.waitForTimeout(1200);
// The date stage is locked until duplicates are resolved; lift the lock to photograph it.
await page.evaluate(() => { window.filterHandler.strictMode = false; window.filterHandler.setMode('unreviewed'); });
await page.waitForTimeout(2500);
await page.dblclick('#unified-grid .thumbnail');
await page.waitForTimeout(2500);
await page.screenshot({ path: `${out}/current-viewer-dates.png` });
console.log(JSON.stringify({ mode: await page.evaluate(() => window.filterHandler.getCurrentMode()), errors }));
await browser.close();
