// Screenshots of states the other scripts skip: paused, open stage and chip menus, narrow widths.
import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const URL0 = process.env.E2E_URL || 'http://127.0.0.1:5057';
const out = process.env.E2E_OUT || 'e2e-out/shots'; fs.mkdirSync(out, { recursive: true });
const S = process.env.E2E_WALK_SAMPLES || 'TestImages';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.addInitScript(t => localStorage.setItem('theme-preference', t), process.env.E2E_THEME || 'dark');
const errors = [], log = [];
page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); });
page.on('pageerror', e => errors.push('PAGEERROR ' + String(e).slice(0, 200)));
const shot = n => page.screenshot({ path: `${out}/state-${n}.png` });
await page.goto(URL0 + '/');
await page.setInputFiles('#file-input', fs.readdirSync(S).filter(n => !n.endsWith('.db')).map(n => fs.realpathSync(`${S}/${n}`)));
await page.waitForSelector('#job-section[data-state="processing"]', { timeout: 60000 });
await page.click('#pause-btn').catch(e => log.push('no pause: ' + e.message.slice(0, 60)));
await page.waitForTimeout(2500); await shot('paused');
log.push(['paused', await page.evaluate(() => ({ status: document.querySelector('#job-section').dataset.status, btn: document.querySelector('#pause-btn')?.textContent.trim() }))]);
await page.click('#pause-btn').catch(() => {});
await page.waitForSelector('#workflow-track[data-state="review"]', { timeout: 240000 });
await page.waitForTimeout(3000);
await page.click('.mode-segment.active .seg-chevron'); await page.waitForTimeout(500); await shot('stage-menu');
log.push(['stage menu', await page.evaluate(() => [...document.querySelectorAll('.seg-dropdown .seg-dropdown-item')].map(e => e.textContent.trim().slice(0, 40)))]);
await page.keyboard.press('Escape'); await page.mouse.click(1270, 790); await page.waitForTimeout(300);
await page.click('.filter-chip:not(.chip-disabled) .chip-zone-menu', { timeout: 4000 }).catch(e => log.push('no chip menu: ' + e.message.slice(0, 60))); await page.waitForTimeout(500); await shot('chip-menu');
await page.mouse.click(1270, 790); await page.waitForTimeout(300);
await page.click('#ab-selection-btn .chip-chevron', { timeout: 4000 }).catch(e => log.push('no selection menu: ' + e.message.slice(0, 60))); await page.waitForTimeout(500); await shot('selection-menu');
await page.mouse.click(1270, 790);
for (const [w, h] of [[1024, 768], [768, 1024], [390, 844]]) {
  await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(900); await shot(`w${w}-grid`);
  log.push([`w${w}`, await page.evaluate(() => ({ overflowX: document.documentElement.scrollWidth - window.innerWidth, wide: [...document.querySelectorAll('#job-section *')].filter(e => e.getBoundingClientRect().right > window.innerWidth + 1 && e.offsetParent).slice(0, 6).map(e => (e.id || e.className.toString().split(' ')[0]) + ':' + Math.round(e.getBoundingClientRect().right)), tiles: document.querySelectorAll('.thumbnail').length }))]);
  await (await page.$('.thumbnail')).dblclick(); await page.waitForTimeout(1500); await shot(`w${w}-viewer`);
  await page.keyboard.press('Escape'); await page.waitForTimeout(1000);
}
console.log(JSON.stringify({ log, errors }));
await browser.close();
