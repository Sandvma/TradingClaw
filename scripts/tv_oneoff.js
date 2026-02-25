const { chromium } = require('playwright');

(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser_profiles/clawd', {headless:true, viewport:{width:1280,height:720}});
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', {waitUntil:'domcontentloaded', timeout:60000});
  await page.waitForTimeout(7000);
  await page.screenshot({path:'C:/Users/svmal/clawd/logs/tv_now_dxy.png', fullPage:true});
  console.log('title:', await page.title());
  console.log('has js-symbol-last:', await page.locator('.js-symbol-last').count());
  console.log('has js-symbol-header-ticker:', await page.locator('.js-symbol-header-ticker').count());
  await page.close();
  await ctx.close();
})();
