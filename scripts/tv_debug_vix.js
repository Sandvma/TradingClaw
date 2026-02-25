const { chromium } = require('playwright');
(async()=>{
  const ctx=await chromium.launchPersistentContext('C:/Users/svmal/clawd/browser_profiles/clawd',{headless:true,viewport:{width:1280,height:800}});
  const page=await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/CBOE-VIX/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(10000);
  const snippet=await page.evaluate(()=>document.body.innerText.slice(0,600));
  console.log(JSON.stringify(snippet));
  await ctx.close();
})();
