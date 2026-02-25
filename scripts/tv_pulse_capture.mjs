import fs from 'node:fs/promises';
import path from 'node:path';
import { chromium } from 'playwright';

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';

const urls = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/−/g, '-');
}

function toFloatOrNull(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).trim();
  if (!t) return null;
  // Remove thousands separators
  const cleaned = t.replace(/,/g, '');
  const m = cleaned.match(/[+\-]?\d+(?:\.\d+)?/);
  if (!m) return null;
  const v = Number.parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

async function textOrNull(locator) {
  try {
    const count = await locator.count();
    if (!count) return null;
    const txt = await locator.first().innerText({ timeout: 2000 });
    return txt?.trim() || null;
  } catch {
    return null;
  }
}

async function extractBySelectors(page) {
  const selectorSets = [
    {
      last: '[data-field="last"]',
      change: '[data-field="change"]',
      change_pct:
        '[data-field="change-percent"], [data-field="changePercent"], [data-field="change_pct"]',
    },
    {
      last: '.tv-symbol-price-quote__value',
      change: '.tv-symbol-price-quote__change-value',
      change_pct: '.tv-symbol-price-quote__change-percent',
    },
  ];

  for (const set of selectorSets) {
    const lastTxt = await textOrNull(page.locator(set.last));
    const changeTxt = await textOrNull(page.locator(set.change));
    const pctTxt = await textOrNull(page.locator(set.change_pct));

    const last = toFloatOrNull(lastTxt);
    const change = toFloatOrNull(changeTxt);
    const change_pct = pctTxt && pctTxt.includes('%') ? toFloatOrNull(pctTxt) : null;

    if (last !== null || change !== null || change_pct !== null) {
      return { last, change, change_pct };
    }
  }

  return { last: null, change: null, change_pct: null };
}

async function extractByAria(page, ticker) {
  try {
    const snap = await page.accessibility.snapshot({ interestingOnly: false });
    const flat = flattenA11y(snap);

    const tickRe = new RegExp(`\\b${ticker}\\b`);
    let idx = flat.findIndex(
      (n) => n && typeof n.name === 'string' && tickRe.test(n.name)
    );
    if (idx === -1) return { last: null, change: null, change_pct: null };

    // Walk forward looking for numeric static text, then change, then percent.
    const nums = [];
    let pct = null;

    for (let i = idx + 1; i < Math.min(flat.length, idx + 400); i++) {
      const n = flat[i];
      if (!n || typeof n.name !== 'string') continue;
      const name = normMinus(n.name).trim();
      if (!name) continue;

      // Skip obvious noise
      if (/^(USD|US DOLLAR|INDEX|As of)/i.test(name)) continue;

      if (pct === null && /%/.test(name)) {
        const v = toFloatOrNull(name);
        if (v !== null) {
          pct = v;
          break;
        }
      }

      const v = toFloatOrNull(name);
      if (v !== null) {
        nums.push(v);
        if (nums.length >= 2 && pct !== null) break;
        // keep going until percent found
      }

      // If we have last + change, look specifically for percent next
      if (nums.length >= 2 && pct === null) {
        // continue
      }

      if (nums.length >= 3 && pct === null) {
        // In case percent isn't tagged with %, bail
        break;
      }

      if (nums.length >= 2 && pct !== null) break;
    }

    const last = nums.length >= 1 ? nums[0] : null;
    const change = nums.length >= 2 ? nums[1] : null;
    const change_pct = pct;

    if (last !== null || change !== null || change_pct !== null) {
      return { last, change, change_pct };
    }

    return { last: null, change: null, change_pct: null };
  } catch {
    return { last: null, change: null, change_pct: null };
  }
}

async function extractByRegexNearTicker(page, ticker) {
  try {
    // Try to focus on the top quote header
    const header = page.locator('header, [class*="symbol-header"], [class*="header"], [class*="quote"], [class*="price-quote"]').first();
    const headerText = await header.innerText({ timeout: 3000 }).catch(() => null);
    const bodyText = headerText || (await page.locator('body').innerText({ timeout: 3000 }).catch(() => ''));
    const txt = normMinus(bodyText).replace(/\u00A0/g, ' ');

    // Look for ticker followed by three numbers (last, change, pct)
    // Example: "DXY 103.45 +0.12 +0.11%"
    const re = new RegExp(`\\b${ticker}\\b[^0-9+\\-]*([0-9.,]+)\\s*([+\\-]?[0-9.,]+)\\s*([+\\-]?[0-9.,]+)\\s*%`);
    const m = txt.match(re);
    if (!m) return { last: null, change: null, change_pct: null };
    return {
      last: toFloatOrNull(m[1]),
      change: toFloatOrNull(m[2]),
      change_pct: toFloatOrNull(m[3]),
    };
  } catch {
    return { last: null, change: null, change_pct: null };
  }
}

async function extractSymbol(page, ticker, url) {
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });

  // Give the quote header time to render.
  await Promise.race([
    page.waitForSelector('.tv-symbol-price-quote__value', { timeout: 15000 }).catch(() => null),
    page.waitForSelector('[data-field="last"]', { timeout: 15000 }).catch(() => null),
    page.waitForTimeout(15000),
  ]);

  // Dismiss cookie/consent if present (best effort)
  const consentButtons = [
    'button:has-text("Accept")',
    'button:has-text("I agree")',
    'button:has-text("Agree")',
    'button:has-text("Got it")',
  ];
  for (const sel of consentButtons) {
    const btn = page.locator(sel).first();
    if (await btn.count().catch(() => 0)) {
      await btn.click({ timeout: 1000 }).catch(() => {});
    }
  }

  // 1) ARIA snapshot extraction (matches "refs=aria" requirement)
  let out = await extractByAria(page, ticker);

  // 2) Structured selectors (fallback)
  if (out.last === null && out.change === null && out.change_pct === null) {
    out = await extractBySelectors(page);
  }

  // 3) Regex on visible text (last resort)
  if (out.last === null && out.change === null && out.change_pct === null) {
    out = await extractByRegexNearTicker(page, ticker);
  }

  return out;
}

async function main() {
  const ts = new Date().toISOString();
  let browser;
  let context;

  const result = {
    ts,
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };

  try {
    await fs.mkdir(path.dirname(OUT_PATH), { recursive: true });
    await fs.mkdir(PROFILE_DIR, { recursive: true });

    // Use persistent context to better match a real browser profile ("profile=clawd")
    context = await chromium.launchPersistentContext(PROFILE_DIR, {
      headless: true,
      viewport: { width: 1400, height: 900 },
      userAgent:
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
      locale: 'en-US',
      timezoneId: 'America/Costa_Rica',
    });

    for (const [ticker, url] of Object.entries(urls)) {
      const page = await context.newPage();
      try {
        const data = await extractSymbol(page, ticker, url);
        result.symbols[ticker] = data;
      } catch {
        result.symbols[ticker] = { last: null, change: null, change_pct: null };
      } finally {
        await page.close().catch(() => {});
      }
    }
  } catch {
    // ignore; we'll still write file
  } finally {
    if (context) await context.close().catch(() => {});
    if (browser) await browser.close().catch(() => {});

    // Always write output file
    await fs.writeFile(OUT_PATH, JSON.stringify(result, null, 2) + '\n', 'utf8');
  }
}

main();
