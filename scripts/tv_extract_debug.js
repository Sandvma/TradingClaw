const { chromium } = require('playwright');

(async () => {
  const context = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', {
    headless: true,
    viewport: { width: 1280, height: 800 },
    userAgent:
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    locale: 'en-US',
    timezoneId: 'UTC',
  });

  const page = await context.newPage();
  await page.goto('https://www.tradingview.com/symbols/CBOE-VIX/', { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(6000);

  const res = await page.evaluate(() => {
    const pickEl = (selList) => {
      for (const sel of selList) {
        const el = document.querySelector(sel);
        if (el && el.textContent && el.textContent.trim()) return el;
      }
      return null;
    };
    const pickPctEl = (selList) => {
      for (const sel of selList) {
        const el = document.querySelector(sel);
        const t = (el?.textContent || '').trim();
        if (el && t && t.includes('%')) return el;
      }
      return null;
    };
    const lastEl = pickEl(['[data-field="last"]', '[data-field="close"]', 'header [class*="last"]', '[class*="last"]']);
    const changeEl = pickEl(['[data-field="change"]', 'header [class*="change"]', '[class*="change"]']);
    let pctEl = pickPctEl([
      '[data-field="changePercent"]',
      '[data-field="change_percent"]',
      '[data-field="change-percent"]',
      'header [class*="percent"]',
      '[class*="percent"]',
    ]);
    if (!pctEl) {
      const container = (changeEl && (changeEl.parentElement || changeEl.closest('div'))) ||
        (lastEl && (lastEl.parentElement || lastEl.closest('div'))) ||
        document.querySelector('header') ||
        document.body;
      const nearby = Array.from(container.querySelectorAll('span,div'));
      pctEl = nearby.find(el => {
        const t = (el.textContent || '').trim();
        return t.includes('%') && t.length <= 18 && /[-+\u2212]?\d*\.?\d+%/.test(t);
      }) || null;
    }
    return {
      last: lastEl?.textContent?.trim() || null,
      change: changeEl?.textContent?.trim() || null,
      pct: pctEl?.textContent?.trim() || null,
      lastSel: lastEl ? lastEl.getAttribute('data-field') || lastEl.className : null,
      changeSel: changeEl ? changeEl.getAttribute('data-field') || changeEl.className : null,
      pctSel: pctEl ? pctEl.getAttribute('data-field') || pctEl.className : null,
    };
  });

  console.log(JSON.stringify(res, null, 2));
  await context.close();
})();
