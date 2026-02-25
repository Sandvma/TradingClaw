const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\.browser_profiles\\clawd';

const urls = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-').trim();
}

function toFloatOrNull(s) {
  if (s == null) return null;
  const x = parseFloat(normMinus(String(s)).replace(/,/g, ''));
  return Number.isFinite(x) ? x : null;
}

async function extractSymbol(page, symbolLabel) {
  // Strategy:
  // 1) Find the ticker label text node in top header (TradingView quote section).
  // 2) From its nearest quote header container, collect visible text pieces.
  // 3) Pick first numeric right after label as last, then next numeric as change, then next % as change_pct.

  // Wait for quote header area to load.
  await page.waitForLoadState('domcontentloaded');

  // Some regions are cookie/consent gated.
  // Best-effort dismiss common consent dialogs.
  const dismissers = [
    'button:has-text("Accept")',
    'button:has-text("I agree")',
    'button:has-text("Agree")',
    'button:has-text("Aceptar")',
    'button:has-text("OK")',
  ];
  for (const sel of dismissers) {
    try {
      const btn = page.locator(sel).first();
      if (await btn.count()) {
        await btn.click({ timeout: 500, force: true }).catch(() => {});
      }
    } catch (_) {}
  }

  // Ensure label exists somewhere.
  await page.waitForTimeout(1500);

  const data = await page.evaluate((label) => {
    function isVisible(el) {
      if (!el) return false;
      const style = window.getComputedStyle(el);
      if (style && (style.visibility === 'hidden' || style.display === 'none')) return false;
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0;
    }

    function collectTextNodes(root) {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode(node) {
          const t = (node.nodeValue || '').trim();
          if (!t) return NodeFilter.FILTER_REJECT;
          const parent = node.parentElement;
          if (!parent) return NodeFilter.FILTER_REJECT;
          if (!isVisible(parent)) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        }
      });
      const out = [];
      let n;
      while ((n = walker.nextNode())) out.push((n.nodeValue || '').trim());
      return out;
    }

    // Find an element containing the ticker label.
    // TradingView uses different DOMs; match exact label within small elements.
    const candidates = Array.from(document.querySelectorAll('span, a, div')).filter(el => {
      const t = (el.textContent || '').trim();
      return t === label;
    }).filter(isVisible);

    if (!candidates.length) return { ok: false, reason: 'label_not_found' };

    // Choose the candidate closest to top of page (header area)
    candidates.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
    const el = candidates[0];

    // Climb to a reasonable container (quote header row)
    let container = el;
    for (let i = 0; i < 10; i++) {
      if (!container.parentElement) break;
      container = container.parentElement;
      const txt = (container.textContent || '');
      // If container includes a percent sign and some digits, it's likely quote header
      if (/%/.test(txt) && /\d/.test(txt) && txt.length < 500) break;
    }

    // Collect text nodes from container
    let pieces = collectTextNodes(container);

    // Fallback: if too few pieces, broaden to parent container
    if (pieces.length < 6 && container.parentElement) {
      pieces = collectTextNodes(container.parentElement);
    }

    // De-duplicate consecutive identical pieces
    const dedup = [];
    for (const p of pieces) {
      if (!dedup.length || dedup[dedup.length - 1] !== p) dedup.push(p);
    }

    // Find label index, then scan forward for numeric, numeric, percent.
    const idx = dedup.findIndex(p => p === label);
    if (idx === -1) return { ok: false, reason: 'label_missing_in_pieces', pieces: dedup.slice(0, 50) };

    const numRe = /^[-−+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^[-−+]?\d+(?:\.\d+)?$/;
    const pctRe = /^[-−+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%$|^[-−+]?\d+(?:\.\d+)?%$/;

    // Helper: TradingView sometimes splits the last price into two text nodes (e.g. "97.06" then "7").
    function maybeJoinSplitDecimal(main, next) {
      if (!main || !next) return null;
      const m = String(main);
      const n = String(next);
      if (/^\d+\.\d{2}$/.test(m) && /^\d$/.test(n)) return m + n; // 97.06 + 7 => 97.067
      return null;
    }

    let last = null, change = null, change_pct = null;

    for (let i = idx + 1; i < dedup.length; i++) {
      const p = dedup[i];

      if (last == null && numRe.test(p)) {
        // Join a possible split decimal digit.
        const joined = maybeJoinSplitDecimal(p, dedup[i + 1]);
        if (joined) { last = joined; i++; continue; }
        last = p;
        continue;
      }

      if (last != null && change == null && numRe.test(p)) { change = p; continue; }
      if (last != null && change != null && change_pct == null && pctRe.test(p)) { change_pct = p; break; }
    }

    return { ok: true, last, change, change_pct, debugPieces: dedup.slice(Math.max(0, idx - 5), idx + 25) };
  }, symbolLabel);

  if (!data.ok) return { last: null, change: null, change_pct: null, _debug: data };

  const last = toFloatOrNull(data.last);
  const change = toFloatOrNull(data.change);
  const change_pct = toFloatOrNull(String(data.change_pct ?? '').replace('%', ''));

  return { last, change, change_pct, _debug: data };
}

(async () => {
  const ts = new Date().toISOString();
  let browser;
  const symbolsOut = { DXY: { last: null, change: null, change_pct: null }, VIX: { last: null, change: null, change_pct: null } };
  const debug = {};

  try {
    fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
    fs.mkdirSync(PROFILE_DIR, { recursive: true });

    browser = await chromium.launchPersistentContext(PROFILE_DIR, {
      headless: true,
      viewport: { width: 1280, height: 800 },
      userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36',
    });

    for (const [sym, url] of Object.entries(urls)) {
      const page = await browser.newPage();
      try {
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
        await page.waitForTimeout(2500);
        const res = await extractSymbol(page, sym);
        symbolsOut[sym] = { last: res.last, change: res.change, change_pct: res.change_pct };
        debug[sym] = res._debug;
      } catch (e) {
        debug[sym] = { ok: false, reason: 'exception', message: String(e?.message || e) };
      } finally {
        await page.close().catch(() => {});
      }
    }

    const out = {
      ts,
      source: 'tradingview',
      symbols: symbolsOut,
    };

    fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2), 'utf8');

    // Write debug alongside for troubleshooting (non-required; safe).
    const dbgPath = OUT_PATH.replace(/\.json$/i, '.debug.json');
    fs.writeFileSync(dbgPath, JSON.stringify({ ts, debug }, null, 2), 'utf8');
  } catch (e) {
    // Ensure we still write a file per spec even on total failure.
    try {
      fs.mkdirSync(path.dirname(OUT_PATH), { recursive: true });
      const out = {
        ts,
        source: 'tradingview',
        symbols: { DXY: { last: null, change: null, change_pct: null }, VIX: { last: null, change: null, change_pct: null } },
      };
      fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2), 'utf8');
    } catch (_) {}
    process.exitCode = 1;
  } finally {
    if (browser) await browser.close().catch(() => {});
  }
})();
