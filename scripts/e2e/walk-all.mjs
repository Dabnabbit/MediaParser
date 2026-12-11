// Walk a whole job with a larger, mixed set (default: TestImages/, real photos, git-ignored) and
// screenshot every stage and state. For looking at, not asserting: it reports counts, console
// errors and failed requests. Screenshots contain the real photos; they stay in e2e-out/.
import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const URL0 = process.env.E2E_URL || 'http://127.0.0.1:5057';
const out = process.env.E2E_OUT || 'e2e-out/shots'; fs.mkdirSync(out, { recursive: true });
const S = process.env.E2E_WALK_SAMPLES || 'TestImages';
const theme = process.env.E2E_THEME || 'dark';
const mime = n => /\.mp4$/i.test(n) ? 'video/mp4' : /\.png$/i.test(n) ? 'image/png' : /\.jpe?g$/i.test(n) ? 'image/jpeg' : 'application/octet-stream';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.addInitScript(t => localStorage.setItem('theme-preference', t), theme);
const errors = [], failed = [];
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); });
page.on('pageerror', e => errors.push('PAGEERROR ' + String(e).slice(0, 200)));
page.on('response', r => { if (r.status() >= 400) failed.push(r.status() + ' ' + r.url().replace(URL0, '').slice(0, 80)); });
const log = [];
const shot = async name => { await page.screenshot({ path: `${out}/walk-${name}.png` }); };
const state = () => page.evaluate(() => {
  const c = window.appStore.get('counts') || {};
  return { mode: window.appStore.get('mode'), ...Object.fromEntries(['duplicates', 'similar', 'unreviewed', 'reviewed', 'discards', 'failed', 'high', 'medium', 'low'].map(k => [k, c[k] || 0])),
    banner: document.querySelector('#stage-banner:not([hidden])')?.innerText.replace(/\s+/g, ' ').slice(0, 70) || null,
    tiles: document.querySelectorAll('.thumbnail').length };
});
const note = async name => { const s = await state(); log.push([name, s]); await shot(name); return s; };
const confirm = async () => { const ok = await page.waitForSelector('.modal-confirm-btn', { timeout: 4000 }).catch(() => null); if (ok) await ok.click(); await page.waitForTimeout(4000); return !!ok; };
const setMode = async m => { await page.evaluate(m => { window.filterHandler.setMode(m); }, m); await page.waitForTimeout(1800); };
const viewer = async name => {
  const t = await page.$('.thumbnail'); if (!t) return;
  await t.dblclick(); await page.waitForTimeout(1600); await shot(name);
  await page.keyboard.press('Escape'); await page.waitForTimeout(900);
};

await page.goto(URL0 + '/');
// paths, not buffers: the client streams them to the remote browser (buffers are capped at 50 MB)
const files = fs.readdirSync(S).filter(n => !n.endsWith('.db')).map(n => fs.realpathSync(`${S}/${n}`));
await page.setInputFiles('#file-input', files);
await page.waitForTimeout(1500); await shot('01-processing');
await page.waitForSelector('#workflow-track[data-state="review"]', { timeout: 240000 });
await page.waitForTimeout(3000);

let s = await note('02-duplicates'); await viewer('03-duplicates-viewer');
if (s.duplicates) { await page.click('#stage-banner .btn-primary').catch(() => {}); log.push(['dup banner confirm', await confirm()]); }
s = await state();
if (s.duplicates) { await page.evaluate(() => { window.filterHandler.autoResolveByConfidence('duplicates', null); }); log.push(['dup all confirm', await confirm()]); }

s = await note('04-similar');
if (s.similar) {
  await viewer('05-similar-viewer');
  // compare layout on a similar group
  const t = await page.$('.thumbnail'); await t.dblclick(); await page.waitForTimeout(1400);
  await page.click('.viewport-mode-btn[data-mode="compare"]').catch(() => {}); await page.waitForTimeout(1200); await shot('06-similar-compare');
  await page.keyboard.press('Escape'); await page.waitForTimeout(900);
  await page.click('#stage-banner .btn-secondary').catch(() => {}); log.push(['similar keep-all confirm', await confirm()]);
}

s = await note('07-unreviewed'); await viewer('08-unreviewed-viewer');
// stage menu open
await page.click('.mode-segment[data-mode="unreviewed"] .seg-caret, .mode-segment.active .seg-dropdown-toggle').catch(() => {}); await page.waitForTimeout(500); await shot('09-stage-menu'); await page.keyboard.press('Escape');
if (await page.$('#stage-banner .btn-primary')) { await page.click('#stage-banner .btn-primary'); log.push(['accept H confirm', await confirm()]); }
s = await note('10-unreviewed-after-accept');
// a selection, to see the selection state
const tiles = await page.$$('.thumbnail');
if (tiles.length > 2) { await tiles[0].click(); await tiles[2].click({ modifiers: ['Control'] }); await page.waitForTimeout(500); await shot('11-selection'); await page.keyboard.press('Escape'); }
if (s.unreviewed) { await page.evaluate(() => { window.filterHandler._bulkReviewAll('mark_reviewed', 'unreviewed'); }); log.push(['mark all reviewed confirm', await confirm()]); }

await setMode('reviewed'); await note('12-reviewed'); await viewer('13-reviewed-viewer');
await setMode('discarded'); await note('14-discarded'); await viewer('15-discarded-viewer');
await setMode('failed'); await note('16-failed');
await setMode('reviewed');
await page.click('#settings-gear-btn'); await page.waitForTimeout(900); await shot('17-settings');
await page.keyboard.press('Escape'); await page.waitForTimeout(500);
log.push(['export ready', await page.evaluate(() => !!document.querySelector('.phase-export.export-ready'))]);
if (process.env.E2E_EXPORT === '1') {
  await page.click('.phase-export'); await page.waitForTimeout(700); await shot('18-export-confirm');
  log.push(['export confirm', await confirm()]); await shot('19-exporting');
  await page.waitForFunction(() => document.querySelector('#job-section')?.dataset.state !== 'processing', null, { timeout: 120000 }).catch(() => {});
  await page.waitForTimeout(2500); await shot('20-export-done'); log.push(['after export', await page.evaluate(() => document.querySelector('#job-section')?.dataset.state)]);
  const m = await page.$('.modal-panel'); if (m) log.push(['modal', (await m.innerText()).replace(/\s+/g, ' ').slice(0, 200)]);
}
console.log(JSON.stringify({ log, errors: errors.slice(0, 15), failed: [...new Set(failed)].slice(0, 15) }));
await browser.close();
