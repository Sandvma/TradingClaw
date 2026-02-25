const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\pw-profile-clawd';

const SYMBOLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-'); // normalize Unicode minus
}

function parseNum(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).trim().replace(/,/g, '');
  const m = t.match(/[-+]?\d*\.?\d+/);
  if (!m) return null;
  const v = parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

function pickAfterLabel(staticTexts, label) {
  const idx = staticTexts.findIndex((t) => t === label || t.endsWith(':' + label));
  if (idx < 0) return { last: null, change: null, change_pct: null };

  const after = staticTexts.slice(idx + 1);

  const numRe = /^[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^[-+]?\d+(?:\.\d+)?$/;
  const pctRe = /^[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%$|^[-+]?\d+(?:\.\d+)?%$/;

  let last = null;
  let change = null;
  let change_pct = null;

  for (const t0 of after) {
    const t = normMinus(String(t0)).trim();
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

function flattenAXStaticTexts(axNode, out) {
  if (!axNode) return;
  const role = axNode.role;
  const name = axNode.name;
  if (role === 'StaticText' && typeof name === 'string') {
    const t = name.replace(/\s+/g, ' ').trim();
    if (t && t.length <= 40) out.push(t);
  }
  const kids = axNode.children || [];
  for (const k of kids) flattenAXStaticTexts(k, out);
}

function extractFromAriaSnapshotText(s) {
  // TradingView "Full chart" view exposes OHLC + change in an accessible text node like:
  // "O 96.937 H 97.156 L 96.802 C 96.884 −0.036 (−0.04%)"
  if (!s) return { last: null, change: null, change_pct: null };
  const t = normMinus(String(s)).replace(/\s+/g, ' ').trim();

  // Try the OHLC line first (best signal).
  const m = t.match(/\bC\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*([-+\-]?[0-9][0-9,]*(?:\.[0-9]+)?)\s*\(([-+\-]?[0-9][0-9,]*(?:\.[0-9]+)?)%\)/);
  if (m) return { last: m[1], change: m[2], change_pct: m[3] };

  // Fallback: sometimes price is present as "<last> Sell ... <last> Buy".
  const m2 = t.match(/\b([0-9][0-9,]*(?:\.[0-9]+)?)\s+Sell\b/);
  if (m2) return { last: m2[1], change: null, change_pct: null };

  return { last: null, change: null, change_pct: null };
}

async function extractQuote(page) {
  // Requirement: take a snapshot with refs=aria. Use Playwright's ariaSnapshot to get a stable
  // accessibility-oriented text view.
  const snap = await page.locator('body').ariaSnapshot().catch(() => null);
  return extractFromAriaSnapshotText(String(snap ?? ''));
}

(async () => {
  const result = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };

  let ctx;
  try {
    ctx = await chromium.launchPersistentContext(PROFILE_DIR, {
      headless: true,
      viewport: { width: 1400, height: 900 },
      userAgent:
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
    });

    for (const [sym, url] of Object.entries(SYMBOLS)) {
      const page = await ctx.newPage();
      page.setDefaultTimeout(30000);

      try {
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });

        // Prefer "Full chart" view; it's much more accessible than the symbol landing page.
        const fullChart = page.getByRole('link', { name: /Full chart/i });
        if (await fullChart.count().catch(() => 0)) {
          await fullChart.first().click({ timeout: 5000 }).catch(() => {});
          await page.waitForLoadState('domcontentloaded').catch(() => {});
        }

        // Retry aria snapshot extraction briefly (pages hydrate after DOMContentLoaded).
        let raw = { last: null, change: null, change_pct: null };
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
          raw = await extractQuote(page);
          if (raw.last != null && raw.change != null && raw.change_pct != null) break;
          await page.waitForTimeout(900);
        }

        result.symbols[sym] = {
          last: parseNum(raw.last),
          change: parseNum(raw.change),
          change_pct: parseNum(raw.change_pct),
        };
      } catch (e) {
        // Keep nulls on failure.
        result.symbols[sym] = { last: null, change: null, change_pct: null };
      } finally {
        await page.close().catch(() => {});
      }
    }
  } catch (e) {
    // If the browser fails entirely, still write a file.
  } finally {
    if (ctx) await ctx.close().catch(() => {});
  }

  fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
  fs.writeFileSync(OUT_PATH, JSON.stringify(result, null, 2) + '\n', 'utf8');
})();
