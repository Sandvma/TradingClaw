const { chromium } = require('playwright');
(async()=>{
  const ctx = await chromium.launchPersistentContext('.tmp_tv_profile3',{headless:true,viewport:{width:1200,height:800},userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'});
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(12000);
  const hits = await page.evaluate(()=>{
    const out=[];
    const leaf=(el)=>el.children.length===0;
    for(const el of Array.from(document.querySelectorAll('body *'))){
      if(!leaf(el)) continue;
      const t=(el.textContent||'').trim();
      if(!t) continue;
      const r=el.getBoundingClientRect();
      if(r.top<0||r.top>220||r.width<5||r.height<5) continue;
      if(/DXY/.test(t) || /TVC/.test(t)) out.push({t, top:Math.round(r.top), left:Math.round(r.left), tag:el.tagName, cls:(el.className||'').toString().slice(0,80)});
    }
    out.sort((a,b)=>a.top-b.top||a.left-b.left);
    return out.slice(0,60);
  });
  console.log(JSON.stringify(hits,null,2));
  await ctx.close();
})();
