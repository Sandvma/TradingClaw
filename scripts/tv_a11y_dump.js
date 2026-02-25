const { chromium } = require('playwright');

function flatten(node, out) {
  if (!node) return;
  if (node.role === 'StaticText') {
    const t = String(node.name ?? node.value ?? '').replace(/\s+/g, ' ').trim();
    if (t) out.push(t);
  }
  for (const ch of node.children ?? []) flatten(ch, out);
}

(async () => {
  const ctx = await chromium.launchPersistentContext('C:/Users/svmal/clawd/.browser_profiles/clawd', {
    headless: true,
    viewport: { width: 1400, height: 900 },
    locale: 'en-US',
  });
  const page = await ctx.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'networkidle', timeout: 60000 });
  await page.waitForTimeout(6000);

  const snap = await page.accessibility.snapshot({ interestingOnly: false });
  const tokens = [];
  flatten(snap, tokens);

  console.log('tokens count', tokens.length);
  const hits = [];
  for (let i = 0; i < tokens.length; i++) {
    if (tokens[i].includes('DXY') || tokens[i].includes('Dollar') || tokens[i].match(/\d+\.\d+/)) {
      hits.push([i, tokens[i]]);
      if (hits.length > 120) break;
    }
  }
  console.log('hits', hits.slice(0, 120));

  await ctx.close();
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
