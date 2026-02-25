const { chromium } = require('playwright');
(async()=>{
  const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';
  const ctx = await chromium.launchPersistentContext(PROFILE_DIR, {
    channel: 'chrome',
    headless: false,
    ignoreDefaultArgs: ['--enable-automation'],
    args: ['--disable-blink-features=AutomationControlled'],
    viewport: { width: 1400, height: 900 },
    locale: 'en-US',
  });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil:'domcontentloaded', timeout: 60000});
  await page.waitForTimeout(6000);
  const html = await page.content();
  console.log('captcha?', /captcha|robot|verify/i.test(html));
  console.log('url:', page.url());
  console.log('title:', await page.title());
  await page.close();
  await ctx.close();
})();
