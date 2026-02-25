const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const PROFILE_DIR = path.join(process.env.USERPROFILE || 'C:\\Users\\svmal', 'clawd', '.browser_profiles', 'clawd');
  const ctx = await chromium.launchPersistentContext(PROFILE_DIR, { headless: true, viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(5000);

  const res = await page.evaluate(() => {
    const header = document.querySelector('header');
    const headerText = header ? header.innerText : null;
    const h1 = document.querySelector('h1')?.innerText || null;

    // Try common quote value selectors
    const candidates = Array.from(document.querySelectorAll('div,span')).slice(0, 5000)
      .map(el => ({
        text: (el.innerText || '').trim(),
        cls: el.className,
        testid: el.getAttribute('data-testid'),
        name: el.getAttribute('data-name'),
      }))
      .filter(x => x.text && /\d/.test(x.text) && x.text.length < 30)
      .slice(0, 50);

    return { h1, headerText: headerText?.slice(0, 500), candidates };
  });

  console.log(JSON.stringify(res, null, 2));
  await ctx.close();
})();
