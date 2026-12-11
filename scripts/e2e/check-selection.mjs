// Selection and viewer-open state live in the store: every view must agree, a mode change must
// clear the selection, and discarding a selection must act on exactly those files.
import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const URL0 = process.env.E2E_URL || 'http://127.0.0.1:5057';
const S = process.env.E2E_SAMPLES || 'tests/e2e-samples';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
const errors = [];
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); });
page.on('pageerror', e => errors.push('PAGEERROR ' + String(e).slice(0, 200)));
await page.goto(URL0 + '/');
const files = fs.readdirSync(S).map(n => ({ name: n, mimeType: n.endsWith('.txt') ? 'text/plain' : 'image/jpeg', buffer: fs.readFileSync(`${S}/${n}`) }));
await page.setInputFiles('#file-input', files);
await page.waitForSelector('#workflow-track[data-state="review"]', { timeout: 90000 });
await page.waitForTimeout(2500);
const snap = () => page.evaluate(() => {
  const st = window.appStore, tm = window.resultsHandler.getTileManager();
  return { store: [...st.get('selection')].length, handler: window.selectionHandler.selectedIds.size, tiles: tm.selectedIds.size,
    same: st.get('selection') === window.selectionHandler.selectedIds && st.get('selection') === tm.selectedIds && st.get('selection') === window.resultsHandler.selectedFiles,
    dom: document.querySelectorAll('.thumbnail.selected').length, label: document.querySelector('#ab-selection-count')?.textContent.trim(),
    viewer: st.get('viewerActive'), body: document.body.classList.contains('viewport-active'), mode: st.get('mode'), discards: st.get('counts').discards || 0 };
});
const steps = [];
const t = await page.$$('.thumbnail');
await t[0].click(); await t[1].click({ modifiers: ['Control'] }); await t[3].click({ modifiers: ['Control'] });
await page.waitForTimeout(400); steps.push(['3 selected', await snap()]);
await t[1].click({ modifiers: ['Control'] }); await page.waitForTimeout(300); steps.push(['one off', await snap()]);
await page.evaluate(() => { window.filterHandler.strictMode = false; window.filterHandler.setMode('unreviewed'); });
await page.waitForTimeout(1500); steps.push(['mode changed', await snap()]);
const u = await page.$$('.thumbnail');
await u[0].click(); await u[1].click({ modifiers: ['Control'] }); await page.waitForTimeout(300); steps.push(['2 selected', await snap()]);
await page.keyboard.press('Delete'); await page.waitForTimeout(600);
const ok = await page.$('.modal-confirm-btn'); if (ok) await ok.click();
await page.waitForTimeout(2500); steps.push(['discarded', await snap()]);
await (await page.$('.thumbnail')).dblclick(); await page.waitForTimeout(1500); steps.push(['viewer open', await snap()]);
await page.keyboard.press('Escape'); await page.waitForTimeout(1200); steps.push(['viewer closed', await snap()]);
console.log(JSON.stringify({ steps, errors }));
await browser.close();
