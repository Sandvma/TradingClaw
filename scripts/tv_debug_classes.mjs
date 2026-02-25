import { chromium } from 'playwright';
const PROFILE_DIR = 'C:/Users/svmal/clawd/.browser_profile_clawd';
const url = process.argv[2];
const ctx = await chromium.launchPersistentContext(PROFILE_DIR, { headless: true, viewport: { width: 1280, height: 720 } });
const page = await ctx.newPage();
await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
await page.waitForTimeout(5000);
const data = await page.evaluate(() => {
  const vis = (el) => {
    const st = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 0 && r.height > 0;
  };
  const els = Array.from(document.querySelectorAll('[class]')).filter(vis);
  const hits = [];
  for (const el of els) {
    const cls = String(el.className);
    if (/change/i.test(cls) || /percent/i.test(cls) || /js-symbol/.test(cls)) {
      const txt = (el.textContent || '').trim();
      if (txt && txt.length < 80) hits.push({ cls, txt });
    }
    if (hits.length >= 200) break;
  }
  return hits;
});
console.log(JSON.stringify(data, null, 2));
await page.close();
await ctx.close();
