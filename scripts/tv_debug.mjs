import { chromium } from 'playwright';

const url = process.argv[2] || 'https://www.tradingview.com/symbols/TVC-DXY/';
const outDir = 'C:\\Users\\svmal\\clawd\\logs';

(async () => {
  const userDataDir = 'C:\\Users\\svmal\\clawd\\.browser\\clawd';
  const ctx = await chromium.launchPersistentContext(userDataDir, { headless: true, viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(5000);
  await page.screenshot({ path: `${outDir}\\tv_debug.png`, fullPage: false });
  const html = await page.content();
  await (await import('fs')).promises.writeFile(`${outDir}\\tv_debug.html`, html);

  const info = await page.evaluate(() => {
    const title = document.title;
    const h1 = document.querySelector('h1')?.innerText || null;
    const priceEl = document.querySelector('[data-testid="symbol-price-quote"], .tv-symbol-price-quote') || null;
    const priceText = priceEl ? priceEl.innerText : null;
    const headerText = (document.querySelector('header')?.innerText || '').slice(0, 5000);
    return { title, h1, hasPriceEl: !!priceEl, priceText, headerText };
  });
  await (await import('fs')).promises.writeFile(`${outDir}\\tv_debug.json`, JSON.stringify(info, null, 2));

  await page.close();
  await ctx.close();
})();
