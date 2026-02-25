const { chromium } = require('playwright');
(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser-profiles/clawd', {headless:true, viewport:{width:1400,height:900}});
  for (const p of ctx.pages()) await p.close().catch(()=>{});
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/CBOE-VIX/', {waitUntil:'domcontentloaded', timeout:60000});
  await page.waitForTimeout(6000);
  const info = await page.evaluate(()=>{
    const grab = (sel) => Array.from(document.querySelectorAll(sel)).slice(0,10).map(e=>({cls:(e.className||'').toString(), text:(e.textContent||'').trim()}));
    return {
      url: location.href,
      title: document.title,
      last: grab('.js-symbol-last'),
      chg: grab('.js-symbol-change'),
      chgPt: grab('.js-symbol-change-pt'),
      changeValue: grab('[class*="changeValue" i]')
    };
  });
  console.log(JSON.stringify(info,null,2));
  await page.close();
  await ctx.close();
})();
