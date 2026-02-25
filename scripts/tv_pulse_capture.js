const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:/Users/svmal/clawd/logs/tradingview_pulse.json';
const userDataDir = 'C:/Users/svmal/clawd/pw-profile-clawd';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/'
};

function normMinus(s) {
  return (s ?? '').replace(/[−‒–—]/g, '-');
}

function parseNumberFromToken(token) {
  if (!token) return null;
  const t = normMinus(String(token)).replace(/,/g, '').trim();
  // accept tokens like 96.884 or -0.036
  const m = t.match(/^-?\d+(?:\.\d+)?/);
  if (!m) return null;
  const v = parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

function parsePercentFromToken(token) {
  if (!token) return null;
  const t = normMinus(String(token)).replace(/,/g, '').trim();
  const m = t.match(/^-?\d+(?:\.\d+)?(?=%)/);
  if (!m) return null;
  const v = parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

function extractFromBodyText(symbol, bodyText) {
  const lines = String(bodyText || '')
    .split(/\r?\n/)
    .map(l => l.trim())
    .filter(Boolean);

  // Find the first occurrence of the ticker label as a standalone line.
  let i = lines.findIndex(l => l === symbol);
  if (i < 0) {
    // fallback: look for line that contains symbol surrounded by spaces
    i = lines.findIndex(l => new RegExp(`(^|\\s)${symbol}($|\\s)`).test(l));
  }
  if (i < 0) return { last: null, change: null, change_pct: null };

  let last = null, change = null, change_pct = null;

  // scan forward for first numeric token => last
  for (let j = i + 1; j < Math.min(i + 25, lines.length); j++) {
    const n = parseNumberFromToken(lines[j]);
    if (n !== null) { last = n; i = j; break; }
  }

  // next numeric token => change
  for (let j = i + 1; j < Math.min(i + 25, lines.length); j++) {
    const n = parseNumberFromToken(lines[j]);
    if (n !== null) { change = n; i = j; break; }
  }

  // next percent token => change_pct
  for (let j = i + 1; j < Math.min(i + 25, lines.length); j++) {
    const p = parsePercentFromToken(lines[j]);
    if (p !== null) { change_pct = p; break; }
  }

  return { last, change, change_pct };
}

(async ()=>{
  const result = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    }
  };

  let ctx;
  try {
    ctx = await chromium.launchPersistentContext(userDataDir, {
      headless: true,
      viewport: { width: 1400, height: 900 },
      locale: 'en-US',
      timezoneId: 'UTC'
    });

    for (const [sym, url] of Object.entries(URLS)) {
      const page = await ctx.newPage();
      try {
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
        await page.waitForTimeout(8000);
        const bodyText = await page.locator('body').innerText({ timeout: 30000 });
        result.symbols[sym] = extractFromBodyText(sym, bodyText);
      } catch (e) {
        // keep nulls
        result.symbols[sym] = { last: null, change: null, change_pct: null };
      } finally {
        await page.close().catch(()=>{});
      }
    }
  } catch (e) {
    // keep defaults
  } finally {
    if (ctx) {
      // close any remaining tabs/pages and browser
      await ctx.close().catch(()=>{});
    }
  }

  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.writeFileSync(OUT_PATH, JSON.stringify(result, null, 2));
})();
