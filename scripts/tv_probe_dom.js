const { chromium } = require('playwright');
const PROFILE_DIR='C:\\Users\\svmal\\clawd\\.browser\\clawd';
async function probe(url){
  const ctx=await chromium.launchPersistentContext(PROFILE_DIR,{headless:true,viewport:{width:1280,height:800},locale:'en-US'});
  const page=await ctx.newPage();
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:45000});
  await page.waitForTimeout(6000);
  const candidates = [
    '[data-testid*="quote"]',
    '[class*="quote"]',
    '[class*="Quote"]',
    '[class*="header"]',
    'header',
  ];
  for (const sel of candidates){
    const n = await page.locator(sel).count().catch(()=>0);
    if(n>0){
      const txt = await page.locator(sel).first().innerText().catch(()=>null);
      console.log('selector',sel,'count',n,'firstText',txt && txt.slice(0,200).replace(/\s+/g,' '));
    }
  }
  const h1 = await page.locator('h1').first().innerText().catch(()=>null);
  console.log('h1',h1);
  const bodyText = await page.locator('body').innerText().catch(()=>null);
  console.log('body snippet', bodyText ? bodyText.slice(0,500).replace(/\s+/g,' ') : null);
  await page.close();
  await ctx.close();
}
probe(process.argv[2]).catch(e=>{console.error(e);process.exit(1);});
