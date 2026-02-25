const { chromium } = require('playwright');
(async()=>{
  const ctx = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', { headless: true, viewport: {width:1280,height:800} });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/CBOE-VIX/', { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(5000);
  console.log('title:', await page.title());
  console.log('count VIX occurrences:', ((await page.locator('body').innerText()).match(/\bVIX\b/gi)||[]).length);
  const bodyText=(await page.locator('body').innerText()).slice(0,800).replace(/\s+/g,' ');
  console.log('body snippet:', bodyText);
  await page.screenshot({ path: 'C:\\Users\\svmal\\clawd\\logs\\vix_headless.png' });
  await ctx.close();
})();
