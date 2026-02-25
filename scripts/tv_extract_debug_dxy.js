const { chromium } = require('playwright');

(async () => {
  const context = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', {
    headless: true,
    viewport: { width: 1280, height: 800 },
    userAgent:
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    locale: 'en-US',
    timezoneId: 'UTC',
  });

  const page = await context.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(6000);

  const res = await page.evaluate(() => {
    const last = document.querySelector('[class*="lastBlock"], [data-field="last"], [data-field="close"]')?.textContent?.trim() || null;
    const change = document.querySelector('[class*="changeBlock"], [data-field="change"]')?.textContent?.trim() || null;
    return { last, change };
  });

  console.log(JSON.stringify(res, null, 2));
  await context.close();
})();
