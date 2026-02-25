const { chromium } = require('playwright');

(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser_profiles/clawd', { headless:true });
  const page = await ctx.newPage();
  const hits = [];
  page.on('response', (resp)=>{
    const url = resp.url();
    if (/scanner|quote|symbol|profile|markets/i.test(url)) {
      hits.push({ url, status: resp.status() });
    }
  });
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil:'domcontentloaded', timeout:60000 });
  await page.waitForTimeout(8000);
  console.log('hits', hits.slice(0,60));
  await ctx.close();
})();
