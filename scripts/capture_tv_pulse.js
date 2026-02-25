const { chromium } = require('playwright');

const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/\u2212/g, '-'); // Unicode minus
}

function toFloatOrNull(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).replace(/,/g, '').trim();
  if (!t) return null;
  const m = t.match(/[-+]?\d*\.?\d+/);
  if (!m) return null;
  const v = Number.parseFloat(m[0]);
  return Number.isFinite(v) ? v : null;
}

async function extractFromNextData(page) {
  const nd = await page.evaluate(() => window.__NEXT_DATA__);
  // Heuristic search for fields that look like price/change
  // Try common paths used by TradingView symbol pages.
  const candidates = [];
  function walk(obj, path = '') {
    if (!obj || typeof obj !== 'object') return;
    for (const [k, v] of Object.entries(obj)) {
      const p = path ? `${path}.${k}` : k;
      if (v && typeof v === 'object') {
        if (
          ('last' in v || 'price' in v) &&
          ('change' in v || 'ch' in v) &&
          ('changePercent' in v || 'chp' in v || 'change_pct' in v)
        ) {
          candidates.push({ path: p, v });
        }
        walk(v, p);
      }
    }
  }
  walk(nd);
  return { nd, candidates };
}

async function extractFromDom(page) {
  // TradingView symbol pages expose quote values with stable-ish classes:
  // - last: .js-symbol-last
  // - change: .js-symbol-change
  // - change %: .js-symbol-change-pt
  // There can be many matches on the page (watchlists, tickers). We take the top-most visible one.
  return await page.evaluate(() => {
    function normMinus(s){return (s??'').replace(/\u2212/g,'-');}

    function pickTopMostText(selector) {
      const els = Array.from(document.querySelectorAll(selector));
      const scored = els.map(el => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        const visible = rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
        const text = (el.textContent || '').replace(/\s+/g,' ').trim();
        return { el, top: rect.top, left: rect.left, visible, text };
      }).filter(x => x.visible && x.text);

      scored.sort((a,b) => (a.top - b.top) || (a.left - b.left));
      return scored[0]?.text ?? null;
    }

    const last = pickTopMostText('.js-symbol-last');

    // Percent is directly available.
    const changePctEl = (() => {
      const els = Array.from(document.querySelectorAll('.js-symbol-change-pt'));
      const scored = els.map(el => {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        const visible = rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
        const text = (el.textContent || '').replace(/\s+/g,' ').trim();
        return { el, top: rect.top, left: rect.left, visible, text };
      }).filter(x => x.visible && x.text);
      scored.sort((a,b) => (a.top - b.top) || (a.left - b.left));
      return scored[0]?.el ?? null;
    })();

    const change_pct = changePctEl ? normMinus((changePctEl.textContent || '').trim()) : null;

    // Absolute change is typically a sibling in the same parent, e.g. "−0.139−0.14%".
    let change = null;
    if (changePctEl && changePctEl.parentElement) {
      const pt = normMinus((changePctEl.parentElement.textContent || '').replace(/\s+/g,' ').trim());
      // Parent often looks like: "−0.139−0.14%". Remove the percent part and parse what's left.
      const withoutPct = pt.replace(/[-+]?\d*[\.,]?\d+\s*%/, '').trim();
      const m = withoutPct.match(/[-+]?\d*[\.,]?\d+/);
      if (m) change = m[0];
    }

    return {
      last: last ? normMinus(last) : null,
      change: change ? normMinus(change) : null,
      change_pct: change_pct ? normMinus(change_pct) : null,
    };
  });
}

async function main() {
  const browser = await chromium.launchPersistentContext(PROFILE_DIR, {
    headless: true,
    viewport: { width: 1400, height: 900 },
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
  });

  const results = {};
  try {
    for (const [sym, url] of Object.entries(URLS)) {
      const page = await browser.newPage();
      try {
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
        await page.waitForTimeout(4000);

        // Best-effort extraction via DOM.
        const dom = await extractFromDom(page);

        // Parse floats
        results[sym] = {
          last: toFloatOrNull(dom.last),
          change: toFloatOrNull(dom.change),
          change_pct: toFloatOrNull(dom.change_pct),
        };

        // If all null, attempt __NEXT_DATA__ heuristics.
        if (results[sym].last == null && results[sym].change == null && results[sym].change_pct == null) {
          const { candidates } = await extractFromNextData(page);
          if (candidates.length) {
            const v = candidates[0].v;
            const last = v.last ?? v.price;
            const change = v.change ?? v.ch;
            const changePercent = v.changePercent ?? v.chp ?? v.change_pct;
            results[sym] = {
              last: toFloatOrNull(last),
              change: toFloatOrNull(change),
              change_pct: toFloatOrNull(changePercent),
            };
          }
        }

      } catch (e) {
        results[sym] = { last: null, change: null, change_pct: null };
      } finally {
        await page.close().catch(() => {});
      }
    }
  } finally {
    // Close all pages/tabs
    await browser.close().catch(() => {});
  }

  const out = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: results,
  };

  const fs = require('fs');
  const path = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
  fs.mkdirSync(require('path').dirname(path), { recursive: true });
  fs.writeFileSync(path, JSON.stringify(out, null, 2));
  console.log('WROTE', path);
  console.log(JSON.stringify(out));
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
