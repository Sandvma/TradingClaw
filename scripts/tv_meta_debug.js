const { chromium } = require('playwright');

(async () => {
  const context = await chromium.launchPersistentContext(
    'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd',
    { headless: true }
  );
  const page = await context.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', {
    waitUntil: 'domcontentloaded',
    timeout: 45000,
  });
  await page.waitForTimeout(2000);
  const meta = await page.evaluate(() => ({
    og: document.querySelector('meta[property="og:description"]')?.getAttribute('content') || null,
    desc: document.querySelector('meta[name="description"]')?.getAttribute('content') || null,
    title: document.title,
    url: location.href,
  }));
  console.log(JSON.stringify(meta, null, 2));
  await context.close();
})();
