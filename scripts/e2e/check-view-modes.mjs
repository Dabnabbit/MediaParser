// In each viewer layout (carousel, compare, fullscreen) the tiles must stay inside the stage:
// below the header + file-count bar and left of the details panel.
import { chromium } from '/root/pw-browser/node_modules/playwright-core/index.mjs';
import fs from 'fs';
const URL0 = process.env.E2E_URL || 'http://127.0.0.1:5057';
const out = process.env.E2E_OUT || 'e2e-out/shots'; fs.mkdirSync(out, { recursive: true });
const S = process.env.E2E_SAMPLES || 'tests/e2e-samples';
const browser = await chromium.connect('ws://127.0.0.1:3210/');
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
await page.addInitScript(() => localStorage.setItem('theme-preference', 'dark'));
const errors = [];
page.on('pageerror', e => errors.push(String(e).slice(0, 200)));
await page.goto(URL0 + '/');
const files = fs.readdirSync(S).map(n => ({ name: n, mimeType: n.endsWith('.txt') ? 'text/plain' : 'image/jpeg', buffer: fs.readFileSync(`${S}/${n}`) }));
await page.setInputFiles('#file-input', files);
await page.waitForSelector('#workflow-track[data-state="review"]', { timeout: 90000 });
await page.waitForTimeout(2500);
await page.dblclick('#unified-grid .thumbnail');
await page.waitForTimeout(2000);
const result = {};
for (const mode of ['carousel', 'compare', 'fullscreen']) {
  await page.click(`.viewport-mode-btn[data-mode="${mode}"]`);
  await page.waitForTimeout(1500);
  result[mode] = await page.evaluate(() => {
    const top = window.getViewportTop();
    const right = window.innerWidth - (document.body.classList.contains('viewport-details-open') ? 360 : 0);
    const tiles = [...document.querySelectorAll('.thumbnail[data-vp-pos="prev"], .thumbnail[data-vp-pos="current"], .thumbnail[data-vp-pos="next"]')]
      .filter(t => getComputedStyle(t).visibility !== 'hidden')
      .map(t => { const r = t.getBoundingClientRect(); return { pos: t.dataset.vpPos, l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom) }; });
    const bad = tiles.filter(t => t.t < top || t.r > right + 1 || t.l < 0 || t.b > window.innerHeight);
    return { top, right, tiles, outside: bad.map(b => b.pos) };
  });
  await page.screenshot({ path: `${out}/view-${mode}.png` });
}
console.log(JSON.stringify({ result, errors }));
await browser.close();
