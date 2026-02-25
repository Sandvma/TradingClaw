const { chromium } = require('playwright');
(async()=>{
  const url=process.argv[2];
  const ctx=await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd',{headless:true,viewport:{width:1280,height:720}});
  const page=await ctx.newPage();
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(6000);

  const info = await page.evaluate(()=>{
    const top = document.querySelector('header') || document.body;
    const text = (top.innerText||'').replace(/\s+/g,' ').trim();
    const snippets=[];
    const sels=[
      '[data-name*="symbol"]',
      '[data-testid*="quote"]',
      '[class*="symbol"]',
      '[class*="quote"]',
    ];
    for(const sel of sels){
      const el=document.querySelector(sel);
      if(el){
        snippets.push({sel, text:(el.innerText||'').replace(/\s+/g,' ').trim().slice(0,300)});
      }
    }
    return { headerText: text.slice(0,600), snippets };
  });
  console.log(JSON.stringify(info,null,2));

  await page.close();
  await ctx.close();
})();
