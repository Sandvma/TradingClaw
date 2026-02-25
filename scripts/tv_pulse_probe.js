const { chromium } = require('playwright');

(async ()=>{
  const userDataDir = 'C:/Users/svmal/clawd/pw-profile-clawd';
  const ctx = await chromium.launchPersistentContext(userDataDir, {
    headless: true,
    viewport: { width: 1400, height: 900 },
    locale: 'en-US',
    timezoneId: 'UTC'
  });

  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(8000);
  console.log('title:', await page.title());

  const h1 = await page.locator('h1').first().innerText().catch(()=>null);
  console.log('h1:', h1);

  const bodyText = await page.locator('body').innerText().catch(()=>"");
  console.log('body sample:', bodyText.slice(0, 600));

  await ctx.close();
})();
