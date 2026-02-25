const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

function normMinus(s){
  return (s ?? '').replace(/\u2212/g,'-'); // Unicode minus
}

function toFloatOrNull(s){
  if (s == null) return null;
  const t = normMinus(String(s)).replace(/,/g,'').trim();
  if (!t) return null;
  const n = Number.parseFloat(t);
  return Number.isFinite(n) ? n : null;
}

function extractFromText(bodyText, label){
  try{
    const lines = bodyText.split(/\r?\n/).map(l=>l.trim()).filter(Boolean);
    const idx = lines.findIndex(l => l === label);
    if (idx === -1) return { last:null, change:null, change_pct:null };

    let lastStr = null;
    let changeStr = null;
    let pctStr = null;

    // scan forward looking for: number, signed number, percent
    const numRe = /^[-+\u2212]?\d{1,3}(?:,\d{3})*(?:\.\d+)?$/;
    const pctRe = /^[-+\u2212]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%$/;

    for (let i = idx + 1; i < Math.min(lines.length, idx + 50); i++){
      const l = lines[i];
      if (!lastStr && numRe.test(l)) { lastStr = l; continue; }
      if (lastStr && !changeStr && numRe.test(l)) { changeStr = l; continue; }
      if (lastStr && changeStr && !pctStr && pctRe.test(l)) { pctStr = l; break; }
    }

    return {
      last: toFloatOrNull(lastStr),
      change: toFloatOrNull(changeStr),
      change_pct: toFloatOrNull(pctStr ? pctStr.replace('%','') : null)
    };
  } catch {
    return { last:null, change:null, change_pct:null };
  }
}

async function captureSymbol(page, label, url){
  await page.goto(url, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(7000);
  const bodyText = await page.locator('body').innerText().catch(()=>null);
  if (!bodyText) return { last:null, change:null, change_pct:null };
  return extractFromText(bodyText, label);
}

(async()=>{
  const outFile = 'C:/Users/svmal/clawd/logs/tradingview_pulse.json';
  fs.mkdirSync(path.dirname(outFile), { recursive: true });

  const userDataDir = 'C:/Users/svmal/clawd/.pw-profile-clawd';
  const ctx = await chromium.launchPersistentContext(userDataDir, {
    headless: true,
    viewport: { width: 1280, height: 800 },
  });

  const result = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {
      DXY: { last:null, change:null, change_pct:null },
      VIX: { last:null, change:null, change_pct:null },
    }
  };

  try {
    const page1 = await ctx.newPage();
    result.symbols.DXY = await captureSymbol(page1, 'DXY', 'https://www.tradingview.com/symbols/TVC-DXY/');
    await page1.close().catch(()=>{});

    const page2 = await ctx.newPage();
    result.symbols.VIX = await captureSymbol(page2, 'VIX', 'https://www.tradingview.com/symbols/CBOE-VIX/');
    await page2.close().catch(()=>{});
  } catch (e) {
    // keep nulls on failure; still write file
    result.error = String(e && e.message ? e.message : e);
  } finally {
    await ctx.close().catch(()=>{});
  }

  fs.writeFileSync(outFile, JSON.stringify(result, null, 2));
  process.stdout.write(outFile + '\n');
})();
