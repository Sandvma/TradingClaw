const { chromium } = require('playwright');

(async () => {
  const b = await chromium.launch({ headless: true });
  const p = await b.newPage();

  const hits = [];
  p.on('response', async (resp) => {
    const url = resp.url();
    if (!/tradingview\.com/.test(url)) return;
    if (!/(quote|price|symbol|scanner|snapshot|data)/i.test(url)) return;
    hits.push({ url, status: resp.status(), ct: resp.headers()['content-type'] });
  });

  await p.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'networkidle', timeout: 60000 });
  await p.waitForTimeout(5000);

  console.log('hits', hits.slice(0, 50));
  console.log('total', hits.length);

  await b.close();
})();
