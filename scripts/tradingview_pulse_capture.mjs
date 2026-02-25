import { chromium } from 'playwright';
import fs from 'fs/promises';
import path from 'path';

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\.browser\\clawd';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-');
}

function parseNumberMaybe(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).trim().replace(/,/g, '');
  const m = t.match(/^[+-]?(?:\d+\.?\d*|\d*\.?\d+)(?:[eE][+-]?\d+)?/);
  if (!m) return null;
  const v = Number.parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

function parsePercentMaybe(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).trim().replace(/,/g, '');
  const m = t.match(/^[+-]?(?:\d+\.?\d*|\d*\.?\d+)/);
  if (!m) return null;
  const v = Number.parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

function flattenA11y(node, out = []) {
  if (!node) return out;
  const role = node.role ?? null;
  const name = node.name ?? '';
  out.push({ role, name });
  for (const ch of node.children ?? []) flattenA11y(ch, out);
  return out;
}

function extractFromA11y(flat, ticker) {
  // Find the ticker label node first.
  let idx = flat.findIndex(n => (n.name || '').trim() === ticker);
  if (idx < 0) {
    // Fallback: some snapshots may include like "TVC:DXY" or include extra spacing
    idx = flat.findIndex(n => (n.name || '').replace(/\s+/g, '').includes(ticker));
  }
  if (idx < 0) return { last: null, change: null, change_pct: null };

  let last = null, change = null, change_pct = null;

  // Find first numeric after ticker.
  for (let i = idx + 1; i < flat.length; i++) {
    const txt = (flat[i].name || '').trim();
    if (!txt) continue;
    const v = parseNumberMaybe(txt);
    if (v != null) { last = v; idx = i; break; }
  }
  // Find next numeric after last.
  if (last != null) {
    for (let i = idx + 1; i < flat.length; i++) {
      const txt = (flat[i].name || '').trim();
      if (!txt) continue;
      // skip percent here
      if (/%/.test(txt)) continue;
      const v = parseNumberMaybe(txt);
      if (v != null) { change = v; idx = i; break; }
    }
  }
  // Find next percent after change.
  if (change != null) {
    for (let i = idx + 1; i < flat.length; i++) {
      const txt = (flat[i].name || '').trim();
      if (!txt) continue;
      if (!/%/.test(txt)) continue;
      const v = parsePercentMaybe(txt);
      if (v != null) { change_pct = v; break; }
    }
  }

  return { last, change, change_pct };
}

async function captureSymbol(context, sym, url) {
  const page = await context.newPage();
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
    // TradingView is heavy; wait a bit for the quote header to render.
    await page.waitForTimeout(7000);

    // 1) Try DOM-based extraction from the top quote block.
    const domText = await page.evaluate((ticker) => {
      const els = [...document.querySelectorAll('[class*="quote" i]')];
      const texts = els
        .map(el => (el && (el.innerText || el.textContent) || '').trim())
        .filter(t => t && t.length < 2000);

      // Pick the first block that looks like: "DXY\n97.003\nUSD\n+0.083\n+0.09%"
      const wanted = texts.find(t => {
        const norm = t.replace(/\u2212/g, '-');
        return norm.split(/\r?\n/)[0]?.trim() === ticker && /%/.test(norm);
      });
      return wanted || null;
    }, sym);

    if (domText) {
      const lines = normMinus(domText)
        .split(/\r?\n/)
        .map(s => s.trim())
        .filter(Boolean);

      // Find ticker line, then read numeric fields after it.
      const tIdx = lines.findIndex(l => l === sym);
      if (tIdx >= 0) {
        const last = parseNumberMaybe(lines[tIdx + 1]);
        // There is often a currency line (USD); skip non-numeric between last and change.
        let change = null;
        for (let i = tIdx + 2; i < Math.min(lines.length, tIdx + 8); i++) {
          if (/%/.test(lines[i])) continue;
          const v = parseNumberMaybe(lines[i]);
          if (v != null) { change = v; break; }
        }
        let change_pct = null;
        for (let i = tIdx + 2; i < Math.min(lines.length, tIdx + 10); i++) {
          if (!/%/.test(lines[i])) continue;
          const v = parsePercentMaybe(lines[i]);
          if (v != null) { change_pct = v; break; }
        }

        if (last != null && change != null && change_pct != null) {
          return { last, change, change_pct };
        }
      }
    }

    // 2) Fallback: A11y snapshot extraction.
    const snap = await page.accessibility.snapshot({ interestingOnly: false });
    const flat = flattenA11y(snap);

    let res = extractFromA11y(flat, sym);
    if (res.last == null) {
      const alt = sym === 'DXY' ? 'TVC:DXY' : sym === 'VIX' ? 'CBOE:VIX' : sym;
      res = extractFromA11y(flat, alt);
    }
    return res;
  } catch (e) {
    return { last: null, change: null, change_pct: null, error: String(e?.message ?? e) };
  } finally {
    await page.close().catch(() => {});
  }
}

async function main() {
  await fs.mkdir(path.dirname(OUT_PATH), { recursive: true });
  await fs.mkdir(PROFILE_DIR, { recursive: true });

  const context = await chromium.launchPersistentContext(PROFILE_DIR, {
    headless: true,
    viewport: { width: 1400, height: 900 },
    locale: 'en-US',
  });

  const symbols = {};
  try {
    for (const [sym, url] of Object.entries(URLS)) {
      const { last, change, change_pct } = await captureSymbol(context, sym, url);
      symbols[sym] = {
        last: typeof last === 'number' ? last : null,
        change: typeof change === 'number' ? change : null,
        change_pct: typeof change_pct === 'number' ? change_pct : null,
      };
    }
  } finally {
    // Close any remaining pages (tabs)
    await Promise.all(context.pages().map(p => p.close().catch(() => {})));
    await context.close().catch(() => {});
  }

  const out = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols,
  };

  await fs.writeFile(OUT_PATH, JSON.stringify(out, null, 2) + '\n', 'utf8');
}

main().catch(async (e) => {
  const out = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
    error: String(e?.stack ?? e),
  };
  await fs.mkdir(path.dirname(OUT_PATH), { recursive: true });
  await fs.writeFile(OUT_PATH, JSON.stringify(out, null, 2) + '\n', 'utf8');
  process.exitCode = 1;
});
