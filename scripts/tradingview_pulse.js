const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_JSON = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const OUT_DIR = path.dirname(OUT_JSON);

const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\openclaw';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function utcIsoZ() {
  return new Date().toISOString();
}

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-'); // normalize \u2212 (−) to '-'
}

function parseNumber(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).replace(/,/g, '').trim();
  if (!t) return null;
  const m = t.match(/^[+-]?\d+(?:\.\d+)?$/);
  if (!m) return null;
  const v = parseFloat(t);
  return Number.isFinite(v) ? v : null;
}

function parsePercent(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).replace(/,/g, '').trim();
  const m = t.match(/^([+-]?\d+(?:\.\d+)?)%$/);
  if (!m) return null;
  const v = parseFloat(m[1]);
  return Number.isFinite(v) ? v : null;
}

function flattenA11y(node, out = []) {
  if (!node) return out;
  // Playwright a11y snapshot nodes: { role, name, value, children }
  if (node.name && typeof node.name === 'string') {
    // Only keep what looks like visible text; TradingView uses StaticText a lot.
    out.push({ role: node.role, text: node.name });
  }
  if (Array.isArray(node.children)) {
    for (const ch of node.children) flattenA11y(ch, out);
  }
  return out;
}

function findTickerIndex(tokens, ticker) {
  const tt = String(ticker).trim();
  return tokens.findIndex(t => {
    const s = String(t || '').trim();
    if (!s) return false;
    return s === tt || s.endsWith(`:${tt}`) || s.includes(` ${tt}`) || s.includes(tt);
  });
}

function extractAfterTickerFromTokens(tokens, ticker) {
  const idx = findTickerIndex(tokens, ticker);
  if (idx === -1) return { last: null, change: null, change_pct: null };

  let last = null, change = null, change_pct = null;
  for (let i = idx + 1; i < tokens.length && (last === null || change === null || change_pct === null); i++) {
    const raw = (tokens[i] || '').trim();
    if (!raw) continue;

    if (last === null) {
      const v = parseNumber(raw);
      if (v !== null) { last = v; continue; }
    }
    if (last !== null && change === null) {
      const v = parseNumber(raw);
      if (v !== null) { change = v; continue; }
    }
    if (last !== null && change !== null && change_pct === null) {
      const v = parsePercent(raw);
      if (v !== null) { change_pct = v; continue; }
    }
  }

  return { last, change, change_pct };
}

function extractFromBodyText(bodyText, ticker) {
  if (!bodyText) return { last: null, change: null, change_pct: null };
  const tokens = String(bodyText)
    .split(/\r?\n/)
    .map(s => s.trim())
    .filter(Boolean);
  return extractAfterTickerFromTokens(tokens, ticker);
}

// TradingView accessibility API isn't always available depending on Playwright build.
// We keep a11y flatten helpers above for future use, but extraction is based on body text.

async function captureSymbol(context, symbol, url) {
  const page = await context.newPage();
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
    // Give the header quote time to render.
    await page.waitForTimeout(5000);

    // Snapshot (screenshot) for audit/debug.
    const shotPath = path.join(OUT_DIR, `tradingview_${symbol}_pulse.png`);
    await page.screenshot({ path: shotPath, fullPage: true });

    // Body innerText parsing (reliable across Playwright builds)
    const bodyText = await page.innerText('body').catch(() => null);
    let result = extractFromBodyText(bodyText, symbol);

    // If still null, dump debug snippet.
    if (result.last === null && result.change === null && result.change_pct === null) {
      try {
        const title = await page.title().catch(() => null);
        const tokens = (bodyText ? String(bodyText).split(/\r?\n/).map(s => s.trim()).filter(Boolean) : []);
        const dbg = {
          ts: utcIsoZ(),
          symbol,
          url,
          title,
          tickerIndex: findTickerIndex(tokens, symbol),
          sampleTokens: tokens.slice(0, 250),
        };
        fs.writeFileSync(path.join(OUT_DIR, `tradingview_pulse_debug_${symbol}.json`), JSON.stringify(dbg, null, 2));
      } catch {}
    }

    return result;
  } catch (e) {
    try {
      const dbg = {
        ts: utcIsoZ(),
        symbol,
        url,
        error: String(e && e.message ? e.message : e),
      };
      fs.writeFileSync(path.join(OUT_DIR, `tradingview_pulse_error_${symbol}.json`), JSON.stringify(dbg, null, 2));
    } catch {}
    return { last: null, change: null, change_pct: null };
  } finally {
    await page.close().catch(() => {});
  }
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });

  const context = await chromium.launchPersistentContext(PROFILE_DIR, {
    headless: true,
    viewport: { width: 1440, height: 900 },
  });

  try {
    const symbols = {};
    for (const [sym, url] of Object.entries(URLS)) {
      symbols[sym] = await captureSymbol(context, sym, url);
    }

    const payload = {
      ts: utcIsoZ(),
      source: 'tradingview',
      symbols,
    };

    fs.writeFileSync(OUT_JSON, JSON.stringify(payload, null, 2), 'utf8');
  } finally {
    await context.close().catch(() => {});
  }
}

main().catch(err => {
  try {
    fs.mkdirSync(OUT_DIR, { recursive: true });
    const payload = {
      ts: utcIsoZ(),
      source: 'tradingview',
      symbols: {
        DXY: { last: null, change: null, change_pct: null },
        VIX: { last: null, change: null, change_pct: null },
      },
      error: String(err && err.message ? err.message : err),
    };
    fs.writeFileSync(OUT_JSON, JSON.stringify(payload, null, 2), 'utf8');
  } catch {}
  process.exit(1);
});
