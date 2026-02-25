const { chromium } = require('playwright');
(async()=>{
  const url = process.argv[2];
  const context = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', { headless: true });
  const page = context.pages()[0] || await context.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(12000);

  const info = await page.evaluate(() => {
    function pick(sel){
      return Array.from(document.querySelectorAll(sel)).slice(0, 50).map(el => ({
        sel,
        tag: el.tagName,
        cls: el.className,
        text: (el.textContent||'').trim().slice(0,200)
      }));
    }
    const candidates = [
      '[class*="symbol-header"]',
      '[class*="header"]',
      '[class*="quote"]',
      '[class*="last"]',
      '[class*="price"]',
      '[class*="change"]'
    ];
    const results = [];
    for (const s of candidates) results.push(...pick(s));
    // Also: any element with text that looks like percent in first screen
    const all = Array.from(document.querySelectorAll('body *'));
    const percentEls = all.filter(el => (el.textContent||'').includes('%')).slice(0, 30).map(el => ({
      tag: el.tagName,
      cls: el.className,
      text: (el.textContent||'').trim().slice(0,200)
    }));
    return { title: document.title, sample: results.slice(0, 120), percentEls };
  });

  console.log(JSON.stringify(info, null, 2));
  await context.close();
})();
