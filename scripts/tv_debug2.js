const { chromium } = require('playwright');

(async () => {
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser/clawd-debug', { headless: true });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(8000);

  const combos = [
    '.tv-symbol-header-quote .js-symbol-last',
    '.tv-symbol-header__second-line .js-symbol-last',
    '.tv-symbol-header-quote__value .js-symbol-last',
    'div:has(.js-symbol-last):near(:text("DXY"))',
  ];

  for (const sel of combos) {
    const c = await page.locator(sel).count().catch(() => 0);
    console.log(sel, 'count', c);
    if (c) console.log(' text:', await page.locator(sel).first().innerText().catch(() => ''));
  }

  // grab first visible .js-symbol-last
  const last = await page.locator('.js-symbol-last:visible').first().innerText().catch(() => null);
  const chgBlock = await page.locator('[class*="js-symbol-change"]:visible').first().innerText().catch(() => null);
  console.log('visible last:', last);
  console.log('visible change block:', JSON.stringify(chgBlock));

  await page.close();
  await ctx.close();
})();
