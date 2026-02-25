const { chromium } = require('playwright');

(async () => {
  const userDataDir = 'C:/Users/svmal/clawd/.browser/clawd';
  const context = await chromium.launchPersistentContext(userDataDir, {
    headless: true,
    viewport: { width: 1400, height: 900 },
    args: ['--disable-blink-features=AutomationControlled']
  });
  const page = await context.newPage();
  const url = process.argv[2];
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(7000);

  const out = await page.evaluate(() => {
    function brief(el) {
      const t = (el.innerText || '').trim().replace(/\s+/g, ' ');
      return t.slice(0, 300);
    }

    const results = [];
    const selectors = [
      '[data-name="quote-header"]',
      '[data-name="symbol-header"]',
      'div[class*="quote"]',
      'div[class*="header"]',
      'header'
    ];

    for (const sel of selectors) {
      const els = Array.from(document.querySelectorAll(sel));
      for (const el of els) {
        const t = (el.innerText || '').trim();
        if (t && (t.includes('DXY') || t.includes('VIX'))) {
          results.push({ sel, text: brief(el) });
        }
      }
      if (results.length) break;
    }

    const topSpans = Array.from(document.querySelectorAll('span'))
      .map(s => (s.innerText || '').trim())
      .filter(Boolean)
      .slice(0, 80);

    return { results, topSpans };
  });

  console.log(JSON.stringify(out, null, 2));
  await context.close();
})().catch(err => {
  console.error(err);
  process.exit(1);
});
