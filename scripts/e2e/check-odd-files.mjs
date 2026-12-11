import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
// HEIC, a truncated JPEG and an empty file (tests/e2e-odd): HEIC must get a thumbnail, the empty
// file must land in Failed with its reason, nothing may error in the console.
const S = process.env.E2E_ODD || 'tests/e2e-odd'; const out = process.env.E2E_OUT || 'e2e-out/shots';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.addInitScript(() => localStorage.setItem('theme-preference', 'dark'));
const errors = [], failed = [];
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 160)); });
page.on('response', r => { if (r.status() >= 400) failed.push(r.status() + ' ' + r.url().slice(-60)); });
await page.goto(process.env.E2E_URL + '/');
await page.setInputFiles('#file-input', fs.readdirSync(S).map(n => fs.realpathSync(`${S}/${n}`)));
await page.waitForFunction(() => ['complete', 'failed'].includes(document.querySelector('#job-section')?.dataset.state) || document.querySelector('#workflow-track[data-state="review"]'), null, { timeout: 90000 });
await page.waitForTimeout(3500);
const st = () => page.evaluate(() => ({ state: document.querySelector('#job-section').dataset.state, status: document.querySelector('#job-section').dataset.status, mode: appStore.get('mode'), counts: appStore.get('counts'),
  tiles: [...document.querySelectorAll('.thumbnail')].map(t => ({ n: t.querySelector('.thumbnail-filename')?.textContent, ok: t.querySelector('img')?.naturalWidth > 0, d: t.querySelector('.thumbnail-date')?.textContent })),
  toast: document.querySelector('.toast, .notification')?.textContent.trim().slice(0, 120) || null, stats: document.querySelector('.job-header-center')?.innerText.replace(/\s+/g, ' ').slice(0, 80) }));
const log = [['after', await st()]];
await page.screenshot({ path: `${out}/odd-1.png` });
await page.evaluate(() => { window.filterHandler.setMode('failed'); }); await page.waitForTimeout(1800);
log.push(['failed mode', await st()]); await page.screenshot({ path: `${out}/odd-failed.png` });
const t = await page.$('.thumbnail'); if (t) { await t.dblclick(); await page.waitForTimeout(1500); await page.screenshot({ path: `${out}/odd-failed-viewer.png` }); await page.keyboard.press('Escape'); await page.waitForTimeout(800); }
await page.evaluate(() => { window.filterHandler.setMode('unreviewed'); }); await page.waitForTimeout(1800);
const h = await page.$('.thumbnail'); if (h) { await h.dblclick(); await page.waitForTimeout(2000); await page.screenshot({ path: `${out}/odd-viewer.png` });
  log.push(['viewer img', await page.evaluate(() => { const i = document.querySelector('.thumbnail[data-vp-pos="current"] img'); return { src: i?.src.slice(-40), w: i?.naturalWidth }; })]); }
console.log(JSON.stringify({ log, errors, failed: [...new Set(failed)] }));
await browser.close();
