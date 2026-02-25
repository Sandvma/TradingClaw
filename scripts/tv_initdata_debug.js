const { chromium } = require('playwright');

(async () => {
  const b = await chromium.launch({ headless: true });
  const p = await b.newPage();
  await p.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await p.waitForTimeout(5000);
  const data = await p.evaluate(() => window.initData);
  const s = JSON.stringify(data);

  console.log('json len', s.length);
  console.log('has price_snapshot', s.includes('price_snapshot'), 'has priceSnapshot', s.includes('priceSnapshot'));

  const idx = s.indexOf('price');
  console.log('first price idx', idx);
  console.log('snippet', s.slice(Math.max(0, idx - 200), idx + 600));

  await b.close();
})();
