import { chromium } from 'playwright';
import fs from 'fs/promises';
import path from 'path';

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';

const urls = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function parseNum(s) {
  if (s == null) return null;
  const norm = String(s).replace(/\u2212/g, '-').replace(/,/g, '');
  const m = norm.match(/[-+]?\d+(?:\.\d+)?/);
  return m ? Number.parseFloat(m[0]) : null;
}

function parsePct(s) {
  if (s == null) return null;
  const norm = String(s).replace(/\u2212/g, '-').replace(/,/g, '');
  const m = norm.match(/[-+]?\d+(?:\.\d+)?(?=%)/);
  return m ? Number.parseFloat(m[0]) : null;
}

async function extractQuote(page, tickerLabel) {
  try {
    await page.waitForLoadState('domcontentloaded', { timeout: 45000 });
    // TradingView sometimes lazy-loads parts of the header.
    await page.waitForTimeout(2500);

    const result = await page.evaluate(({ tickerLabel }) => {
      const normalizeMinus = (t) => String(t ?? '').replace(/\u2212/g, '-');
      const isNum = (t) => /[-+]?\d+(?:\.\d+)?/.test(normalizeMinus(t));
      const isPct = (t) => /[-+]?\d+(?:\.\d+)?%/.test(normalizeMinus(t));

      const headerSelectors = [
        'div[data-name="quote-head"]',
        'div[class*="quote"]',
        'section',
        'header',
      ];

      let root = null;
      for (const sel of headerSelectors) {
        const el = document.querySelector(sel);
        if (el && el.innerText && el.innerText.includes(tickerLabel)) {
          root = el;
          break;
        }
      }
      if (!root) root = document.body;

      // Tokenize visible text; keeps order approx like aria snapshot.
      const tokens = normalizeMinus(root.innerText)
        .split(/\s+/)
        .map((t) => t.trim())
        .filter(Boolean);

      let idx = tokens.findIndex((t) => t === tickerLabel);
      if (idx < 0) idx = tokens.findIndex((t) => t.includes(tickerLabel));
      if (idx < 0) return { lastTok: null, chTok: null, pctTok: null, tokensSample: tokens.slice(0, 80) };

      // Find first numeric after label
      let lastTok = null;
      let chTok = null;
      let pctTok = null;

      for (let i = idx + 1; i < Math.min(tokens.length, idx + 80); i++) {
        const t = tokens[i];
        if (!lastTok && isNum(t)) {
          lastTok = t;
          continue;
        }
        if (lastTok && !chTok && isNum(t)) {
          chTok = t;
          continue;
        }
        if (chTok && !pctTok && isPct(t)) {
          pctTok = t;
          break;
        }
      }

      // Sometimes percent is like "(-0.12%)" or separate tokens.
      if (chTok && !pctTok) {
        for (let i = idx + 1; i < Math.min(tokens.length, idx + 120); i++) {
          const t = tokens[i];
          if (isPct(t)) { pctTok = t; break; }
        }
      }

      return { lastTok, chTok, pctTok, tokensSample: tokens.slice(Math.max(0, idx - 10), idx + 60) };
    }, { tickerLabel });

    const last = parseNum(result.lastTok);
    const change = parseNum(result.chTok);
    const change_pct = parsePct(result.pctTok);

    return { last, change, change_pct };
  } catch (e) {
    return { last: null, change: null, change_pct: null };
  }
}

async function main() {
  await fs.mkdir(path.dirname(OUT_PATH), { recursive: true });
  await fs.mkdir(PROFILE_DIR, { recursive: true });

  const context = await chromium.launchPersistentContext(PROFILE_DIR, {
    headless: true,
    viewport: { width: 1280, height: 900 },
    locale: 'en-US',
  });

  const symbols = {};
  try {
    for (const [sym, url] of Object.entries(urls)) {
      const page = await context.newPage();
      try {
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
        symbols[sym] = await extractQuote(page, sym);
      } catch (e) {
        symbols[sym] = { last: null, change: null, change_pct: null };
      } finally {
        await page.close().catch(() => {});
      }
    }
  } finally {
    // Close tabs / browser
    await context.close().catch(() => {});
  }

  const payload = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols,
  };

  await fs.writeFile(OUT_PATH, JSON.stringify(payload, null, 2) + '\n', 'utf8');
}

await main();
