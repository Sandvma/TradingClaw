const fs = require('fs');
const { chromium } = require('playwright');

const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';

function flatten(node, out = []) {
  if (!node) return out;
  out.push({ role: node.role, name: node.name });
  if (node.children) for (const c of node.children) flatten(c, out);
  return out;
}

(async () => {
  const url = process.argv[2];
  const ctx = await chromium.launchPersistentContext(PROFILE_DIR, { headless: true, viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(6000);
  const ax = await page.accessibility.snapshot({ interestingOnly: false });
  const flat = flatten(ax);
  const names = flat.map(x => (x.name || '').trim()).filter(Boolean);
  const uniq = Array.from(new Set(names));
  fs.writeFileSync('C:\\Users\\svmal\\clawd\\logs\\tv_ax_names.txt', uniq.slice(0, 5000).join('\n'));
  console.log('total nodes', flat.length, 'unique names', uniq.length);
  console.log('sample matches DXY', uniq.filter(n => n.includes('DXY') || n.includes('VIX') || n.includes('TVC') || n.includes('CBOE')).slice(0, 50));
  await page.close();
  await ctx.close();
})();
