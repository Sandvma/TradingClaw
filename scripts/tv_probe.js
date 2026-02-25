const { chromium } = require('playwright');

(async()=>{
  const ctx = await chromium.launchPersistentContext('.tmp_tv_profile2',{
    headless:true,
    viewport:{width:1200,height:800},
    userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'
  });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(12000);
  const items = await page.evaluate(()=>{
    const re = /[+-]?\d+(?:\.\d+)?%?/;
    const els = Array.from(document.querySelectorAll('body *'));
    const out = [];
    for (const el of els) {
      const txt = (el.textContent || '').trim();
      if (!txt || txt.length>20) continue;
      if (!re.test(txt)) continue;
      const r = el.getBoundingClientRect();
      if (r.width<5 || r.height<5) continue;
      // keep near top
      if (r.top < 0 || r.top > 260) continue;
      out.push({txt, top: Math.round(r.top), left: Math.round(r.left), tag: el.tagName, cls: (el.className||'').toString().slice(0,80)});
    }
    out.sort((a,b)=>a.top-b.top || a.left-b.left);
    // unique by txt+top+left
    const seen=new Set();
    const uniq=[];
    for(const it of out){
      const k=it.txt+'@'+it.top+','+it.left;
      if(seen.has(k)) continue;
      seen.add(k);
      uniq.push(it);
      if(uniq.length>=80) break;
    }
    return uniq;
  });
  console.log(JSON.stringify(items,null,2));
  await page.screenshot({path:'tv_probe.png'});
  await ctx.close();
})();
