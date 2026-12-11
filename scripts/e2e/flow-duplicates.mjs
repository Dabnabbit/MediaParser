// Resolve every duplicate group from the viewer and check the date stage unlocks.
// E2E_KEYS=1 presses K instead of clicking the button.
import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const URL0 = process.env.E2E_URL || 'http://127.0.0.1:5057';
const out = process.env.E2E_OUT || 'e2e-out/shots'; fs.mkdirSync(out, { recursive: true });
const S = process.env.E2E_SAMPLES || 'tests/e2e-samples';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.addInitScript(() => localStorage.setItem('theme-preference', 'dark'));
const errors = [];
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); });
page.on('pageerror', e => errors.push('PAGEERROR ' + String(e).slice(0, 200)));
await page.goto(URL0 + '/');
const files = fs.readdirSync(S).map(n => ({ name: n, mimeType: n.endsWith('.txt') ? 'text/plain' : 'image/jpeg', buffer: fs.readFileSync(`${S}/${n}`) }));
await page.setInputFiles('#file-input', files);
await page.waitForSelector('#workflow-track[data-state="review"]', { timeout: 90000 });
await page.waitForTimeout(2500);
const state = () => page.evaluate(() => ({
  mode: window.appStore.get('mode'), storeCounts: window.appStore.get('counts'),
  locked: [...document.querySelectorAll('.mode-segment.locked')].map(e => e.dataset.mode),
  viewer: !!window.selectionHandler?.viewportController?.isActive,
  modal: document.querySelector('.modal-panel')?.innerText.slice(0, 120) || null,
}));
const steps = [];
steps.push(['start', await state()]);
await page.dblclick('#unified-grid .thumbnail');
await page.waitForTimeout(2000);
for (let i = 0; i < 4; i++) {
  const btn = await page.$('#vp-keep-duplicate');
  if (!btn) break;
  // E2E_KEYS=1 drives the same action from the keyboard
  if (process.env.E2E_KEYS) await page.keyboard.press('k'); else await btn.click();
  await page.waitForTimeout(700);
  const s = await state();
  if (i === 0) await page.screenshot({ path: `${out}/flow-confirm.png` });
  if (s.modal) {
    const ok = await page.$('.modal-confirm-btn');
    if (ok) await ok.click();
  }
  await page.waitForTimeout(2500);
  steps.push([`keep ${i + 1}`, await state()]);
}
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}/flow-after-duplicates.png` });
steps.push(['end', await state()]);
console.log(JSON.stringify({ steps: steps.map(([n, s]) => [n, s.mode, s.storeCounts.duplicates, s.storeCounts.unreviewed, s.storeCounts.discards, s.locked.join(','), s.viewer, s.modal]), errors }, null, 0));
await browser.close();
