const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-'); // U+2212 minus
}

function parseFloatOrNull(s) {
  if (s == null) return null;
  const x = parseFloat(normMinus(String(s)).replace(/,/g, ''));
  return Number.isFinite(x) ? x : null;
}

async function extractSymbol(page, symbol) {
  // Robust approach: search the full visible text for a "symbol ... last ... change ... pct" pattern.
  const raw = await page.evaluate(() => {
    // innerText is closer to what the user sees than textContent.
    return document.body ? document.body.innerText : '';
  });

  if (!raw) return { last: null, change: null, change_pct: null };

  const txt = normMinus(String(raw)).replace(/\s+/g, ' ').trim();
  const escaped = symbol.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&');
  const re = new RegExp(
    escaped +
      '[\\s\\S]*?([0-9]+(?:\\.[0-9]+)?)' +
      '[\\s\\S]*?([+-]?[0-9]+(?:\\.[0-9]+)?)' +
      '[\\s\\S]*?([+-]?[0-9]+(?:\\.[0-9]+)?)%'
  );

  const m = txt.match(re);
  if (!m) return { last: null, change: null, change_pct: null };

  return {
    last: parseFloatOrNull(m[1]),
    change: parseFloatOrNull(m[2]),
    change_pct: parseFloatOrNull(m[3]),
  };
}

async function capture() {
  const result = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };

  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.mkdirSync(PROFILE_DIR, { recursive: true });

  let context;
  try {
    context = await chromium.launchPersistentContext(PROFILE_DIR, {
      headless: true,
      viewport: { width: 1280, height: 800 },
      userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    });

    const page = await context.newPage();

    // DXY
    try {
      await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForTimeout(6000);
      try { await page.accessibility.snapshot(); } catch {} // "Snapshot (refs=aria)" best-effort
      result.symbols.DXY = await extractSymbol(page, 'DXY');
    } catch (_) {
      result.symbols.DXY = { last: null, change: null, change_pct: null };
    }

    // VIX
    try {
      await page.goto('https://www.tradingview.com/symbols/CBOE-VIX/', { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForTimeout(6000);
      try { await page.accessibility.snapshot(); } catch {}
      result.symbols.VIX = await extractSymbol(page, 'VIX');
    } catch (_) {
      result.symbols.VIX = { last: null, change: null, change_pct: null };
    }

    // Close tabs
    await page.close();
  } finally {
    if (context) await context.close();
  }

  fs.writeFileSync(OUT_PATH, JSON.stringify(result, null, 2));
}

capture().catch((err) => {
  // Always write something.
  const fallback = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: { DXY: { last: null, change: null, change_pct: null }, VIX: { last: null, change: null, change_pct: null } },
    error: String(err && err.stack ? err.stack : err),
  };
  try {
    fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
    fs.writeFileSync(OUT_PATH, JSON.stringify(fallback, null, 2));
  } catch {}
  process.exitCode = 1;
});
