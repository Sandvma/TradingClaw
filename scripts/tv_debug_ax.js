const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const PROFILE_DIR = path.join(process.env.USERPROFILE || 'C:\\Users\\svmal', 'clawd', '.browser_profiles', 'clawd');
  const ctx = await chromium.launchPersistentContext(PROFILE_DIR, { headless: true, viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(4000);
  const ax = await page.accessibility.snapshot({ interestingOnly: false });
  function flat(n, out = []) {
    if (!n) return out;
    out.push({ role: n.role, name: n.name });
    if (n.children) for (const c of n.children) flat(c, out);
    return out;
  }
  const f = flat(ax, []);
  const hits = f.map((n, i) => ({ i, ...n }))
    .filter(x => x.name && /DXY|Dollar Index|TVC|U\.S\.|US Dollar/i.test(x.name))
    .slice(0, 50);
  console.log('hits', hits);

  const nums = f.map((n, i) => ({ i, role: n.role, name: n.name }))
    .filter(x => x.name && /%|\d/.test(x.name))
    .slice(0, 120);
  console.log('nums sample', nums);

  await ctx.close();
})();
