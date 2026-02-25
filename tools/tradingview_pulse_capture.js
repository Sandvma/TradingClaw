const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

function utcIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function normalizeMinus(s) {
  return (s ?? '').replace(/−/g, '-');
}

function parseNumToken(tok) {
  if (tok == null) return null;
  const t = normalizeMinus(String(tok)).trim().replace(/,/g, '');
  if (!t) return null;
  // strip trailing percent for number parsing when needed
  const isPct = /%$/.test(t);
  const core = isPct ? t.slice(0, -1) : t;
  if (!/^[-+]?\d+(?:\.\d+)?$/.test(core)) return null;
  const n = parseFloat(core);
  return Number.isFinite(n) ? n : null;
}

async function extractForLabel(page, label) {
  return await page.evaluate((label) => {
    const normalizeMinus = (s) => (s ?? '').replace(/−/g, '-');

    const root = document.querySelector('[data-symbol]')
      || document.querySelector('[class*="quote"]')
      || document.querySelector('header')
      || document.querySelector('[data-name="header"]')
      || document.querySelector('[class*="header"]')
      || document.body;

    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const v = (node.nodeValue || '').replace(/\s+/g, ' ').trim();
        if (!v) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });

    /** @type {string[]} */
    const tokens = [];
    let n;
    while ((n = walker.nextNode())) {
      tokens.push((n.nodeValue || '').replace(/\s+/g, ' ').trim());
    }

    const clean = tokens.map(t => normalizeMinus(t));

    // Find the label token index (exact, or embedded)
    let idx = clean.findIndex(t => t === label);
    if (idx === -1) idx = clean.findIndex(t => t.includes(label));
    if (idx === -1) return { last: null, change: null, change_pct: null, debug: { foundLabel: false } };

    const isNumber = (t) => {
      const s = t.replace(/,/g, '').trim();
      if (!s) return false;
      if (/%$/.test(s)) return false;
      return /^[-+]?\d+(?:\.\d+)?$/.test(s);
    };

    const isPercent = (t) => {
      const s = t.replace(/,/g, '').trim();
      if (!/%$/.test(s)) return false;
      const core = s.slice(0, -1);
      return /^[-+]?\d+(?:\.\d+)?$/.test(core);
    };

    // scan forward for last, change, change_pct
    let lastTok = null;
    let changeTok = null;
    let pctTok = null;

    for (let i = idx + 1; i < clean.length; i++) {
      const t = clean[i];
      if (lastTok == null) {
        if (isNumber(t)) { lastTok = t; continue; }
        continue;
      }
      if (changeTok == null) {
        if (isNumber(t)) { changeTok = t; continue; }
        continue;
      }
      if (pctTok == null) {
        if (isPercent(t)) { pctTok = t; break; }
      }
    }

    return {
      last: lastTok,
      change: changeTok,
      change_pct: pctTok,
      debug: { foundLabel: true, labelIndex: idx, sample: clean.slice(Math.max(0, idx - 5), idx + 25) }
    };
  }, label);
}

async function getSymbol(url, label) {
  const userDataDir = path.join(process.env.USERPROFILE || process.cwd(), 'clawd', '.browser_profiles', 'clawd');
  let context;
  let browser;
  try {
    context = await chromium.launchPersistentContext(userDataDir, {
      headless: true,
      viewport: { width: 1400, height: 900 },
      locale: 'en-US',
    });
    const page = await context.newPage();

    // best-effort: some sites dislike automation; set extra headers
    await page.setExtraHTTPHeaders({
      'Accept-Language': 'en-US,en;q=0.9'
    });

    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForTimeout(2500);

    // Nudge: wait until the label is visible somewhere
    await page.getByText(label, { exact: false }).first().waitFor({ timeout: 20000 }).catch(() => {});
    await page.waitForTimeout(1500);

    const raw = await extractForLabel(page, label);

    // Parse numbers
    const last = parseNumToken(raw.last);
    const change = parseNumToken(raw.change);
    const change_pct = parseNumToken(raw.change_pct);

    // Close tab to avoid buildup
    await page.close({ runBeforeUnload: true }).catch(() => {});

    return {
      last,
      change,
      change_pct,
      _debug: raw.debug,
    };
  } catch (e) {
    return { last: null, change: null, change_pct: null, _error: String(e?.message || e) };
  } finally {
    if (context) {
      await context.close().catch(() => {});
    }
    if (browser) {
      await browser.close().catch(() => {});
    }
  }
}

(async () => {
  const outPath = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
  const outDir = path.dirname(outPath);
  fs.mkdirSync(outDir, { recursive: true });

  const ts = utcIso();
  const result = {
    ts,
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };

  const dxy = await getSymbol('https://www.tradingview.com/symbols/TVC-DXY/', 'DXY');
  result.symbols.DXY = { last: dxy.last, change: dxy.change, change_pct: dxy.change_pct };

  const vix = await getSymbol('https://www.tradingview.com/symbols/CBOE-VIX/', 'VIX');
  result.symbols.VIX = { last: vix.last, change: vix.change, change_pct: vix.change_pct };

  // Always write file, even if extraction failed
  fs.writeFileSync(outPath, JSON.stringify(result, null, 2) + '\n', 'utf8');

  // Optional debug file (kept small)
  const dbgPath = outPath.replace(/\.json$/, '.debug.json');
  fs.writeFileSync(dbgPath, JSON.stringify({ ts, dxy, vix }, null, 2) + '\n', 'utf8');
})().catch((e) => {
  const outPath = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
  const outDir = path.dirname(outPath);
  fs.mkdirSync(outDir, { recursive: true });
  const fail = {
    ts: utcIso(),
    source: 'tradingview',
    symbols: { DXY: { last: null, change: null, change_pct: null }, VIX: { last: null, change: null, change_pct: null } },
    error: String(e?.message || e),
  };
  fs.writeFileSync(outPath, JSON.stringify(fail, null, 2) + '\n', 'utf8');
  process.exit(0);
});
