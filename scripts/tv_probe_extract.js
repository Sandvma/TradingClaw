const { chromium } = require('playwright');

function norm(s){return (s??'').replace(/\u2212/g,'-').replace(/−/g,'-').trim();}

(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser_profiles/clawd', {headless:true, viewport:{width:1280,height:720}});
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', {waitUntil:'domcontentloaded', timeout:60000});
  await page.waitForTimeout(7000);
  const headers = page.locator('.js-symbol-header-ticker');
  const n = await headers.count();
  console.log('headers', n);
  for(let i=0;i<n;i++){
    const h=headers.nth(i);
    const text=norm(await h.innerText().catch(()=>''));
    const last=norm(await h.locator('.js-symbol-last').first().innerText().catch(()=>''));
    const pct=norm(await h.locator('.js-symbol-change-pt').first().innerText().catch(()=>''));
    const m=text.replace(/\s+/g,' ').match(/(-?\d+(?:\.\d+)?)[^\d-]+(-?\d+(?:\.\d+)?)[^\d%-]+(-?\d+(?:\.\d+)?)%/);
    console.log('---',i,'last',last,'pct',pct,'match',m && m.slice(1));
    console.log(text.slice(0,160));
  }
  await page.screenshot({path:'C:/Users/svmal/clawd/logs/tv_probe.png', fullPage:false});
  await page.close();
  await ctx.close();
})();
