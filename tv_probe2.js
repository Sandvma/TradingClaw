const { chromium } = require('playwright');
(async () => {
  const url = process.argv[2];
  const userDataDir = 'C:\\Users\\svmal\\clawd\\pw-profile-clawd';
  const ctx = await chromium.launchPersistentContext(userDataDir, { headless: true, viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(60000);
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForTimeout(3000);
  const data = await page.evaluate(() => {
    const sels = [
      '[data-testid="quote-header"]',
      '[class*="quote-header"]',
      '[class*="symbol-header"]',
      '[class*="tv-symbol-price-quote"]',
      '[class*="last"]'
    ];
    const found = {};
    for (const s of sels) {
      const el = document.querySelector(s);
      if (el) found[s] = el.outerHTML.slice(0, 500);
    }
    return { foundKeys: Object.keys(found), found };
  });
  console.log(JSON.stringify(data, null, 2));
  await ctx.close();
})();
