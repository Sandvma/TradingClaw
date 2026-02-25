const { chromium } = require('playwright');
(async()=>{
  const ctx = await chromium.launch({headless:true});
  const page = await ctx.newPage({viewport:{width:1400,height:900}});
  await page.goto(process.argv[2],{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(5000);

  // Try common TradingView quote selectors
  const selectors = [
    '[data-role="quote-header"]',
    '[data-name="symbol-header"]',
    '[class*="tv-symbol-header"]',
    '[class*="symbolHeader"]',
  ];

  for (const sel of selectors) {
    const loc = page.locator(sel).first();
    const count = await page.locator(sel).count();
    console.log('SEL', sel, 'count', count);
    if (count) {
      const txt = (await loc.innerText().catch(()=>''))?.replace(/\s+/g,' ').trim();
      console.log('TEXT', txt?.slice(0,250));
    }
  }

  const nums = await page.evaluate(()=>{
    const out=[];
    const els=Array.from(document.querySelectorAll('span,div'));
    for(const el of els){
      const t=(el.textContent||'').replace(/\s+/g,' ').trim();
      if (!t) continue;
      if (/^[-+]?\d+[\d,]*\.?\d*%?$/.test(t) && t.length<=12) {
        out.push({t, cls: el.className});
        if(out.length>=30) break;
      }
    }
    return out;
  });
  console.log('NUM_TOKENS', nums.slice(0,20));

  await ctx.close();
})();
