const { chromium } = require('playwright');
(async () => {
  const url = process.argv[2];
  const ctx = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\pw-profile-clawd', { headless: true, viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForSelector('.tv-sticky-symbol-header', { timeout: 60000 });
  const out = await page.evaluate(() => {
    const root = document.querySelector('.tv-sticky-symbol-header') || document;
    const nodes = [...root.querySelectorAll('*')];
    const changeLike = nodes
      .filter(n => [...n.classList].some(c => /change/i.test(c)) && (n.innerText || '').trim())
      .slice(0, 40)
      .map(n => ({ cls: [...n.classList].join(' '), text: (n.innerText || '').trim().replace(/\s+/g, ' ') }));
    const q = {
      jsSymbolLast: root.querySelector('.js-symbol-last')?.innerText ?? null,
      jsSymbolChange: root.querySelector('.js-symbol-change')?.innerText ?? null,
      jsSymbolChangePt: root.querySelector('.js-symbol-change-pt')?.innerText ?? null,
    };
    return { q, changeLike };
  });
  console.log(JSON.stringify(out, null, 2));
  await page.close();
  await ctx.close();
})();
