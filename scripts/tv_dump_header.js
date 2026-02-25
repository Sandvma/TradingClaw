const { chromium } = require('playwright');

(async () => {
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser/clawd', { headless: true });
  const page = await ctx.newPage();
  const url = process.argv[2];
  const label = process.argv[3];
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(2500);
  const arr = await page.evaluate(() => {
    const roots = [];
    const header = document.querySelector('header');
    if (header) roots.push(header);
    const h1 = document.querySelector('h1');
    if (h1) roots.push(h1.closest('header') || h1.parentElement || h1);
    const root = roots[0] || document.body;

    const out = [];
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(n) {
        const t = (n.nodeValue || '').replace(/\s+/g, ' ').trim();
        if (!t) return NodeFilter.FILTER_REJECT;
        const el = n.parentElement;
        if (!el) return NodeFilter.FILTER_REJECT;
        const s = getComputedStyle(el);
        if (s.display === 'none' || s.visibility === 'hidden') return NodeFilter.FILTER_REJECT;
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });

    let n;
    while ((n = w.nextNode())) {
      out.push(n.nodeValue.replace(/\s+/g, ' ').trim());
      if (out.length > 1200) break;
    }

    const dedup = [];
    for (const t of out) {
      if (dedup.length && dedup[dedup.length - 1] === t) continue;
      dedup.push(t);
    }
    return dedup;
  });

  const idx = arr.findIndex(t => t.trim() === label);
  console.log('label', label, 'idx', idx);
  console.log(JSON.stringify(arr.slice(Math.max(0, idx - 20), idx + 100), null, 2));

  await page.close();
  await ctx.close();
})();
