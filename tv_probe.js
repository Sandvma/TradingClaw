const { chromium } = require('playwright');

(async()=>{
  const context = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser/clawd', { headless: true });
  const page = await context.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(7000);

  const info = await page.evaluate(()=>{
    const text = (sel)=>Array.from(document.querySelectorAll(sel))
      .map(e=>e.textContent.trim())
      .filter(Boolean);

    return {
      title: document.title,
      h1: document.querySelector('h1')?.textContent?.trim() || null,
      lastCandidates: text('[data-field="last"]'),
      changeCandidates: text('[data-field="change"]'),
      changePctCandidates: text('[data-field="change_percent"]'),
      topQuoteBlock: Array.from(document.querySelectorAll('div,span'))
        .filter(e=>e.textContent && /DXY/.test(e.textContent) && e.getBoundingClientRect().top < 250)
        .slice(0,20)
        .map(e=>e.textContent.trim())
    };
  });

  console.log(JSON.stringify(info,null,2));
  await context.close();
})();
