const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\.pw-profiles\\openclaw';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-');
}

function toFloatMaybe(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).trim().replace(/,/g, '');
  if (!t) return null;
  const m = t.match(/[-+]?\d+(?:\.\d+)?/);
  if (!m) return null;
  const v = parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

// NOTE: This Playwright build in this environment does not expose page.accessibility.snapshot().
// We therefore do a best-effort extraction using the quote header's DOM text nodes (in document order),
// which mirrors the intended "StaticText after ticker label" logic.

function extractAfterLabel(staticTexts, label) {
  const idx = staticTexts.findIndex((t) => t === label);
  if (idx < 0) return { last: null, change: null, change_pct: null };

  const numRe = /^[-+\u2212]?\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^[-+\u2212]?\d+(?:\.\d+)?$/;
  const pctRe = /^[-+\u2212]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%$|^[-+\u2212]?\d+(?:\.\d+)?%$/;

  let last = null;
  let change = null;
  let change_pct = null;

  for (const t0 of staticTexts.slice(idx + 1)) {
    const t = normMinus(String(t0)).trim();
    if (!t) continue;

    if (last == null && numRe.test(t)) {
      last = t;
      continue;
    }
    if (last != null && change == null && numRe.test(t)) {
      change = t;
      continue;
    }
    if (last != null && change != null && change_pct == null && pctRe.test(t)) {
      change_pct = t;
      break;
    }
  }

  return { last, change, change_pct };
}

async function captureSymbol(ctx, sym, url) {
  const page = await ctx.newPage();
  page.setDefaultTimeout(60000);

  try {
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(8000);

    const staticTexts = await page.evaluate(() => {
      const header =
        document.querySelector('.tv-sticky-symbol-header') ||
        document.querySelector('[data-name="symbol-header"]') ||
        document.querySelector('header') ||
        document.body;

      const out = [];
      const walker = document.createTreeWalker(header, NodeFilter.SHOW_TEXT);
      let n;
      while ((n = walker.nextNode())) {
        const t = (n.nodeValue || '').replace(/\s+/g, ' ').trim();
        if (!t) continue;
        if (t.length > 60) continue;
        out.push(t);
      }
      return out;
    });

    const raw = extractAfterLabel(staticTexts, sym);
    return {
      last: toFloatMaybe(raw.last),
      change: toFloatMaybe(raw.change),
      change_pct: toFloatMaybe((raw.change_pct ?? '').replace('%', '')),
    };
  } catch (e) {
    return { last: null, change: null, change_pct: null };
  } finally {
    await page.close().catch(() => {});
  }
}

(async () => {
  const out = {
    ts: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };

  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.mkdirSync(PROFILE_DIR, { recursive: true });

  let ctx;
  try {
    ctx = await chromium.launchPersistentContext(PROFILE_DIR, {
      headless: true,
      viewport: { width: 1400, height: 900 },
      userAgent:
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    });

    for (const [sym, url] of Object.entries(URLS)) {
      out.symbols[sym] = await captureSymbol(ctx, sym, url);
    }
  } catch (e) {
    // leave nulls
  } finally {
    if (ctx) await ctx.close().catch(() => {});
  }

  fs.writeFileSync(OUT_PATH, JSON.stringify(out), 'utf8');
})();
