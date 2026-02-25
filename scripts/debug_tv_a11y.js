const { chromium } = require('playwright');

(async()=>{
  const context = await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd', { headless: true });
  const page = context.pages()[0] || await context.newPage();
  await page.goto(process.argv[2], { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(8000);
  const a11y = await page.accessibility.snapshot({ interestingOnly: false });
  function flat(node, out = []) {
    if (!node) return out;
    out.push({ role: node.role, name: node.name });
    for (const ch of (node.children || [])) flat(ch, out);
    return out;
  }
  const f = flat(a11y);
  const re = new RegExp(process.argv[3] || 'DXY|VIX|%|\\d+\\.?\\d*', 'i');
  const hits = f.filter(x => x.name && re.test(x.name));
  console.log('flat len', f.length, 'hits', hits.length);
  console.log(hits.slice(0, 300).map(h => `${h.role}: ${h.name}`).join('\n'));
  await context.close();
})();
