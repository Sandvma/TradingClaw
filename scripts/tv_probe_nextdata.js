const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(8000);

  const info = await page.evaluate(() => {
    const title = document.title;
    const next = document.querySelector('#__NEXT_DATA__')?.textContent || null;
    const bodyText = (document.body?.innerText || '').slice(0, 400);
    return { title, hasNext: !!next, nextLen: next ? next.length : 0, bodyText };
  });

  console.log(JSON.stringify(info, null, 2));
  await browser.close();
})();
