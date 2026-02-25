const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(8000);

  const list = await page.evaluate(() => {
    function isVisibleTextNode(n) {
      const el = n.parentElement;
      if (!el) return false;
      const style = window.getComputedStyle(el);
      if (style.visibility === 'hidden' || style.display === 'none') return false;
      const rects = el.getClientRects();
      return rects && rects.length > 0;
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const out = [];
    let node;
    while ((node = walker.nextNode())) {
      const t = (node.nodeValue || '').replace(/\s+/g, ' ').trim();
      if (!t) continue;
      if (!isVisibleTextNode(node)) continue;
      out.push(t);
      if (out.length > 4000) break;
    }
    return out;
  });

  const idx = list.findIndex(x => x === 'DXY');
  console.log('DXY idx', idx);
  console.log('slice around:', list.slice(Math.max(0, idx - 20), idx + 60));

  await browser.close();
})();
