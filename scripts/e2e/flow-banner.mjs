// The stage banner's bulk action: confirm dialog, every H group resolved, next stage unlocked,
// then the dates banner's "Accept all" moves the files to Reviewed.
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
const state = () => page.evaluate(() => {
  const c = window.appStore.get('counts');
  return { mode: window.appStore.get('mode'), dup: c.duplicates, unrev: c.unreviewed, rev: c.reviewed, disc: c.discards,
    banner: document.querySelector('#stage-banner')?.innerText.replace(/\s+/g, ' ').slice(0, 90),
    modal: document.querySelector('.modal-panel')?.innerText.replace(/\s+/g, ' ').slice(0, 140) || null,
    exportReady: !!document.querySelector('.phase-export.export-ready') };
});
const steps = [['start', await state()]];
for (const name of ['duplicates bulk', 'dates bulk']) {
  const btn = await page.$('#stage-banner .btn-primary');
  if (!btn) { steps.push([name + ': no button', await state()]); continue; }
  await btn.click();
  await page.waitForTimeout(800);
  steps.push([name + ' confirm', await state()]);
  const ok = await page.$('.modal-confirm-btn');
  if (ok) await ok.click();
  await page.waitForTimeout(3500);
  steps.push([name + ' done', await state()]);
}
await page.screenshot({ path: `${out}/flow-banner-end.png` });
console.log(JSON.stringify({ steps, errors }, null, 1));
await browser.close();
