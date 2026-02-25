const { chromium } = require('playwright');

(async ()=>{
  const context = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\.browser_profiles\\clawd', { headless:true, viewport:{width:1400,height:900} });
  const page = await context.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', {waitUntil:'domcontentloaded', timeout:60000});
  await page.waitForTimeout(4000);
  const snap = await page.accessibility.snapshot({interestingOnly:false});
  function flat(n,o=[]){
    if(!n) return o;
    o.push({role:n.role,name:n.name});
    (n.children||[]).forEach(c=>flat(c,o));
    return o;
  }
  const a = flat(snap);
  const hits = a.map((x,i)=>({i,...x})).filter(x=>String(x.name||'').toUpperCase().includes('DXY'));
  console.log('hit count', hits.length);
  console.log('first hits', hits.slice(0,10));

  const hit = hits[0];
  if(hit){
    const start = Math.max(0, hit.i-40);
    const end = Math.min(a.length, hit.i+120);
    for(let i=start;i<end;i++){
      const n=a[i];
      const nm=String(n.name||'').replace(/\s+/g,' ').trim();
      if(!nm) continue;
      console.log(i, n.role, nm);
    }
  }

  await page.close();
  await context.close();
})();
