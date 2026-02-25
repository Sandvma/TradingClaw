const { chromium } = require('playwright');
(async()=>{
  const ctx = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', { headless:true, viewport:{width:1280,height:720} });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil:'domcontentloaded', timeout:60000 });
  await page.waitForTimeout(2500);
  const out = await page.evaluate(()=>{
    const ticker='DXY';
    const norm=(s)=> (s??'').replace(/\u2212/g,'-');
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const toks=[]; let n;
    while((n=walker.nextNode())){
      const raw=(n.nodeValue||'').replace(/\s+/g,' ').trim();
      if(!raw) continue;
      raw.split(' ').forEach(t=>t && toks.push(norm(t)));
    }
    const idx=toks.indexOf(ticker);
    return { idx, slice: idx>=0 ? toks.slice(idx, idx+80) : null };
  });
  console.log(JSON.stringify(out,null,2));
  await page.close();
  await ctx.close();
})();
