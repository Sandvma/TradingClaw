const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const USER_DATA_DIR = 'C:\\Users\\svmal\\clawd\\.playwright\\profiles\\clawd';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/−/g, '-');
}

function toFloatOrNull(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).trim().replace(/,/g, '');
  if (!t) return null;
  const m = t.match(/[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?/);
  if (!m) return null;
  const v = parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

function tripletFromBodyText(bodyText, symbol) {
  // Instruction-aligned extraction:
  // - find the ticker label (DXY/VIX)
  // - last = first numeric StaticText after it
  // - change = next numeric StaticText after last
  // - change_pct = next percent StaticText after change
  const lines = normMinus(bodyText)
    .replace(/\u00a0/g, ' ')
    .split(/\r?\n/)
    .map(s => s.trim())
    .filter(Boolean);

  const idx = lines.findIndex(l => l === symbol);
  const start = idx >= 0 ? idx + 1 : 0;

  let last = null, change = null, change_pct = null;

  for (let i = start; i < lines.length; i++) {
    const t = lines[i];
    if (last === null && isNumericLike(t)) {
      last = toFloatOrNull(t);
      continue;
    }
    if (last !== null && change === null && isNumericLike(t)) {
      change = toFloatOrNull(t);
      continue;
    }
    if (last !== null && change !== null && change_pct === null && isPercentLike(t)) {
      change_pct = toFloatOrNull(t);
      break;
    }
  }

  return { last, change, change_pct };
}

function isNumericLike(s) {
  if (!s) return false;
  const t = normMinus(String(s)).trim();
  return /^[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?$/.test(t) || /^[-+]?\d+(?:\.\d+)?$/.test(t);
}

function isPercentLike(s) {
  if (!s) return false;
  const t = normMinus(String(s)).trim();
  return /^[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%$/.test(t) || /^[-+]?\d+(?:\.\d+)?%$/.test(t);
}

async function extractSymbol(page, symbol) {
  const url = URLS[symbol];
  const result = { last: null, change: null, change_pct: null };

  try {
    await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 });
    await page.waitForTimeout(8000);

    const bodyText = await page.locator('body').innerText().catch(() => '');
    if (bodyText) {
      const trip = tripletFromBodyText(bodyText, symbol);
      return Object.assign(result, trip);
    }

    return result;
  } catch {
    return result;
  }
}

(async () => {
  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.mkdirSync(USER_DATA_DIR, { recursive: true });

  const browser = await chromium.launchPersistentContext(USER_DATA_DIR, {
    // TradingView often serves a reduced/blocked experience in headless.
    headless: false,
    viewport: { width: 1280, height: 800 },
    locale: 'en-US',
  });

  try {
    const page = await browser.newPage();

    const symbols = {};
    for (const sym of Object.keys(URLS)) {
      symbols[sym] = await extractSymbol(page, sym);
    }

    // Close tabs to avoid buildup
    for (const p of browser.pages()) {
      try { await p.close(); } catch {}
    }

    const out = {
      ts: new Date().toISOString(),
      source: 'tradingview',
      symbols,
    };

    fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2));
  } finally {
    await browser.close();
  }
})().catch((e) => {
  // Best effort: still write file with nulls
  const fallback = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
    error: String(e && e.stack || e),
  };
  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.writeFileSync(OUT_PATH, JSON.stringify(fallback, null, 2));
  process.exit(0);
});
