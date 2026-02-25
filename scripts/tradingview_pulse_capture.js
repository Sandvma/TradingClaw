const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:/Users/svmal/clawd/logs/tradingview_pulse.json';
const PROFILE_DIR = 'C:/Users/svmal/clawd/.playwright-profiles/clawd';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normalizeMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-'); // normalize U+2212
}

function isNumericToken(s) {
  return /^-?\d+(?:[\.,]\d+)?$/.test(s);
}

function isPercentToken(s) {
  return /^-?\d+(?:[\.,]\d+)?%$/.test(s);
}

function toFloatOrNull(s) {
  if (!s) return null;
  const n = parseFloat(normalizeMinus(s).replace(/,/g, ''));
  return Number.isFinite(n) ? n : null;
}

function extractPulseFromBodyText(bodyText, label) {
  try {
    const tokens = normalizeMinus(bodyText)
      .split(/\r?\n/)
      .map((t) => t.trim())
      .filter(Boolean);

    for (let i = 0; i < tokens.length - 3; i++) {
      if (tokens[i] !== label) continue;
      const maybeLast = tokens[i + 1];
      if (!isNumericToken(maybeLast)) continue;

      let last = toFloatOrNull(maybeLast);
      let change = null;
      let change_pct = null;

      // Find next numeric after last
      for (let j = i + 2; j < Math.min(tokens.length, i + 20); j++) {
        if (isNumericToken(tokens[j])) {
          change = toFloatOrNull(tokens[j]);
          // Find next percent after change
          for (let k = j + 1; k < Math.min(tokens.length, i + 25); k++) {
            if (isPercentToken(tokens[k])) {
              change_pct = toFloatOrNull(tokens[k].replace('%', ''));
              return { last, change, change_pct };
            }
          }
          // If no percent found soon, still return what we have
          return { last, change, change_pct };
        }
      }

      return { last, change, change_pct };
    }

    return { last: null, change: null, change_pct: null };
  } catch {
    return { last: null, change: null, change_pct: null };
  }
}

async function captureSymbol(ctx, symbol, url) {
  const page = await ctx.newPage();
  try {
    await page.goto(url, { waitUntil: 'networkidle', timeout: 90000 });
    await page.waitForTimeout(4000);

    // "snapshot with refs=aria" analogue: capture a screenshot for debugging.
    const safeTs = new Date().toISOString().replace(/[:.]/g, '-');
    const shotDir = path.dirname(OUT_PATH);
    const shotPath = path.join(shotDir, `tradingview_${symbol}_${safeTs}.png`);
    await page.screenshot({ path: shotPath, fullPage: false }).catch(() => {});

    const bodyText = await page.locator('body').innerText();
    return extractPulseFromBodyText(bodyText, symbol);
  } catch {
    return { last: null, change: null, change_pct: null };
  } finally {
    await page.close().catch(() => {});
  }
}

(async () => {
  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });

  const ctx = await chromium.launchPersistentContext(PROFILE_DIR, {
    headless: true,
    viewport: { width: 1280, height: 800 },
  });

  const symbols = {};
  for (const [sym, url] of Object.entries(URLS)) {
    symbols[sym] = await captureSymbol(ctx, sym, url);
  }

  await ctx.close().catch(() => {});

  const out = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols,
  };

  fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2) + '\n', 'utf8');
})().catch((e) => {
  // Best-effort: still write a null structure if something catastrophic happens
  try {
    fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
    fs.writeFileSync(
      OUT_PATH,
      JSON.stringify(
        {
          ts: new Date().toISOString(),
          source: 'tradingview',
          symbols: {
            DXY: { last: null, change: null, change_pct: null },
            VIX: { last: null, change: null, change_pct: null },
          },
          error: String(e && e.message ? e.message : e),
        },
        null,
        2
      ) + '\n',
      'utf8'
    );
  } catch {}
  console.error(e);
  process.exit(1);
});
