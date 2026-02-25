const fs = require('fs');
const { chromium } = require('playwright');

function findSome(html, re, n=5){
  const out=[]; let m;
  const r = new RegExp(re.source, re.flags.includes('g')?re.flags:re.flags+'g');
  while((m=r.exec(html)) && out.length<n){ out.push(m[0].slice(0,200)); }
  return out;
}

(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser_profiles/clawd', {
    headless: true,
    viewport: { width: 1400, height: 900 },
  });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(3000);
  const html = await page.content();
  fs.writeFileSync('C:/Users/svmal/clawd/logs/dxy_debug.html', html, 'utf8');

  console.log('title', await page.title());
  console.log('meta price hints', {
    twitterData1: await page.locator('meta[name="twitter:data1"]').getAttribute('content').catch(()=>null),
    twitterLabel1: await page.locator('meta[name="twitter:label1"]').getAttribute('content').catch(()=>null),
  });

  console.log('matches last_price', findSome(html, /last[_ ]?price\"\s*:\s*\"?-?\d+[.,]?\d*/i));
  console.log('matches price', findSome(html, /\"price\"\s*:\s*\"?-?\d+[.,]?\d*/i));
  console.log('matches lp', findSome(html, /\"lp\"\s*:\s*-?\d+(?:\.\d+)?/i));
  console.log('matches ch', findSome(html, /\"ch\"\s*:\s*-?\d+(?:\.\d+)?/i));
  console.log('matches chp', findSome(html, /\"chp\"\s*:\s*-?\d+(?:\.\d+)?/i));

  await page.screenshot({ path: 'C:/Users/svmal/clawd/logs/dxy_debug.png', fullPage: false }).catch(()=>{});
  await ctx.close();
})();
