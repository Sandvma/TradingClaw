const { chromium } = require('playwright');

(async()=>{
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.playwright/profiles/clawd', { headless:true, viewport:{width:1280,height:800} });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/CBOE-VIX/', { waitUntil:'domcontentloaded', timeout:60000 });
  await page.waitForTimeout(6000);

  const data = await page.evaluate(() => {
    const pick = (sel) => Array.from(document.querySelectorAll(sel)).slice(0, 50).map(e => (e.textContent || '').trim()).filter(Boolean);
    const attrs = (sel) => Array.from(document.querySelectorAll(sel)).slice(0, 50).map(e => ({
      tag: e.tagName,
      text: (e.textContent||'').trim(),
      field: e.getAttribute('data-field'),
      testid: e.getAttribute('data-testid'),
      class: e.className,
    }));

    return {
      title: document.title,
      h1: pick('h1'),
      dataFieldTexts: pick('[data-field]'),
      dataFieldAttrs: attrs('[data-field]'),
      quoteInfo: pick('[data-testid="quote-info"]'),
      quoteInfoAll: pick('[data-testid="quote-info"] *'),
      symbolHeader: pick('[data-testid="symbol-header"]'),
      symbolHeaderAll: pick('[data-testid="symbol-header"] *'),
    };
  });

  console.log(JSON.stringify(data, null, 2));
  await ctx.close();
})().catch(e => { console.error(e); process.exit(1); });
