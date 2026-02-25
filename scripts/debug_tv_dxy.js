const { chromium } = require('playwright');
(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser-profiles/clawd', {headless:true, viewport:{width:1400,height:900}});
  for (const p of ctx.pages()) await p.close().catch(()=>{});
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', {waitUntil:'domcontentloaded', timeout:60000});
  await page.waitForTimeout(6000);
  const info = await page.evaluate(()=>{
    const header = document.querySelector('header') || document.body;
    const pick = (root, sel) => Array.from(root.querySelectorAll(sel)).slice(0, 80).map(e=>({tag:e.tagName, cls:(e.className||'').toString().slice(0,80), name:e.getAttribute('data-name'), field:e.getAttribute('data-field'), text:(e.textContent||'').trim().replace(/\s+/g,' ').slice(0,100)}));
    return {
      url: location.href,
      title: document.title,
      headerText: (header.textContent||'').trim().replace(/\s+/g,' ').slice(0,300),
      dataFieldInHeader: pick(header,'[data-field]'),
      dataNameInHeader: pick(header,'[data-name]'),
      tvSymbolHeader: pick(document,'[class*="tv-symbol-header" i]'),
      priceLike: pick(document,'span').filter(x=>/^[-+\u2212]?\d+(?:\.\d+)?%?$/.test(x.text)).slice(0,40)
    };
  });
  console.log(JSON.stringify(info,null,2));
  await page.close();
  await ctx.close();
})();
