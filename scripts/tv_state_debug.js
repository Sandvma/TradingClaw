const { chromium } = require('playwright');

(async () => {
  const context = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', { headless: true });
  const page = await context.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(4000);

  const info = await page.evaluate(() => {
    const keys = Object.keys(window).filter(k => /state|initial|__|data/i.test(k)).slice(0, 200);
    const has = {
      __INITIAL_STATE__: typeof window.__INITIAL_STATE__ !== 'undefined',
      __TV_DATA__: typeof window.__TV_DATA__ !== 'undefined',
      __NUXT__: typeof window.__NUXT__ !== 'undefined',
    };
    const scripts = Array.from(document.scripts)
      .map(s => s.textContent || '')
      .filter(t => t.includes('last') && t.length < 200000)
      .slice(0, 2)
      .map(t => t.slice(0, 500));

    const dataFieldLast = document.querySelector('[data-field="last"], [data-field="close"]')?.textContent?.trim() || null;
    const change = document.querySelector('[data-field="change"]')?.textContent?.trim() || null;

    return { keys, has, dataFieldLast, change, scriptsCount: scripts.length, scripts };
  });

  console.log(JSON.stringify(info, null, 2));
  await context.close();
})();
