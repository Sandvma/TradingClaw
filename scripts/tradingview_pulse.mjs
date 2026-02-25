import fs from 'fs/promises';
import path from 'path';
import { chromium } from 'playwright';

const OUT_PATH = 'C:\\Users\\svmal\\clawd\\logs\\tradingview_pulse.json';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';

const URLS = {
  DXY: 'https://www.tradingview.com/symbols/TVC-DXY/',
  VIX: 'https://www.tradingview.com/symbols/CBOE-VIX/',
};

function normMinus(s) {
  return (s ?? '').replace(/−/g, '-');
}

function toFloatOrNull(s) {
  if (s == null) return null;
  const t = normMinus(String(s)).replace(/,/g, '').trim();
  if (!t) return null;
  const m = t.match(/[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?/);
  if (!m) return null;
  const n = Number.parseFloat(m[0]);
  return Number.isFinite(n) ? n : null;
}

function tokenIsNumber(tok) {
  return /^[-+]?\d+(?:\.\d+)?$/.test(tok.replace(/,/g, ''));
}
function tokenIsPercent(tok) {
  return /^[-+]?\d+(?:\.\d+)?%$/.test(tok.replace(/,/g, ''));
}

async function extractForSymbol(page, ticker) {
  // Heuristic: get visible text tokens for the top region, find ticker token, then the next numeric, numeric, percent.
  const result = { last: null, change: null, change_pct: null };

  try {
    await page.waitForLoadState('domcontentloaded');
    // Give dynamic quote widgets a moment.
    await page.waitForTimeout(1500);

    const { bigText, aroundText, tokens } = await page.evaluate((ticker) => {
      const norm = (s) => (s ?? '').replace(/\u2212/g, '-');

      const nodes = Array.from(document.querySelectorAll('span, div'))
        .filter((el) => {
          const r = el.getBoundingClientRect();
          if (r.width < 2 || r.height < 2) return false;
          if (r.top < 0) return false;
          if (r.top > 800) return false; // only top portion
          const style = window.getComputedStyle(el);
          if (style.visibility === 'hidden' || style.display === 'none') return false;
          const txt = norm(el.textContent).trim();
          if (!txt) return false;
          return true;
        })
        .slice(0, 900);

      const bigText = norm(nodes.map((n) => n.textContent).join(' '));
      const upper = bigText.toUpperCase();
      const t = String(ticker).toUpperCase();
      let i = upper.indexOf(t);
      if (i === -1) i = upper.indexOf(':' + t);
      const aroundText = i === -1 ? bigText : bigText.slice(Math.max(0, i - 500), i + 700);

      const tokens = aroundText.replace(/\s+/g, ' ').split(' ').map((t) => t.trim()).filter(Boolean);
      return { bigText, aroundText, tokens };
    }, ticker);

    // Regex fallbacks: TradingView often concatenates quote parts (no spaces)
    if (result.last == null || result.change == null || result.change_pct == null) {
      const txt = normMinus(aroundText ?? bigText);

      // A) Top quote header pattern: <TICKER>Market ... <last> ... <change> ... <pct>%
      const marketRe = new RegExp(
        `${ticker}Market[\\s\\S]{0,120}?(\\d[0-9.,]*)[\\s\\S]{0,80}?([\\-+]\\d[0-9.,]*)[\\s\\S]{0,80}?([\\-+]\\d[0-9.,]*)%`,
        'i'
      );
      const mm = txt.match(marketRe);
      if (mm) {
        result.last = toFloatOrNull(mm[1]);
        result.change = toFloatOrNull(mm[2]);
        result.change_pct = toFloatOrNull(mm[3]);
        return result;
      }

      // B) Key-data "open" row sometimes contains last/change/pct concatenated
      const openRe = /open[^0-9]*([0-9.,]+)[\s\S]{0,120}?([\-+]\d[0-9.,]*)[\s\S]{0,80}?([\-+]?\d[0-9.,]*)%/i;
      const mo = txt.match(openRe);
      if (mo) {
        result.last = toFloatOrNull(mo[1]);
        result.change = toFloatOrNull(mo[2]);
        result.change_pct = toFloatOrNull(mo[3]);
        return result;
      }
    }

    const t = ticker.toUpperCase();
    let idx = tokens.findIndex((x) => x.toUpperCase() === t);
    if (idx === -1) {
      // Sometimes ticker shown as TVC:DXY or CBOE:VIX
      idx = tokens.findIndex((x) => x.toUpperCase().endsWith(':' + t));
    }
    if (idx === -1) {
      // Fallback: just scan from start
      idx = 0;
    }

    // Scan forward for last/change/change_pct
    let lastTok = null, changeTok = null, pctTok = null;
    for (let i = idx; i < tokens.length; i++) {
      const tok = tokens[i];
      const clean = tok.replace(/,/g, '').replace(/[()]/g, '');

      const isNum = /^[-+]?\d+(?:\.\d+)?$/.test(clean);
      const isPctInline = clean.includes('%') && toFloatOrNull(clean) != null;

      if (lastTok == null && isNum) {
        lastTok = clean;
        continue;
      }
      if (lastTok != null && changeTok == null && isNum) {
        changeTok = clean;
        continue;
      }

      if (lastTok != null && changeTok != null && pctTok == null) {
        // Case A: token is like (+0.42%)
        if (isPctInline) {
          pctTok = clean;
          break;
        }
        // Case B: percent sign is a separate token: 0.42 %
        const next = tokens[i + 1];
        if (isNum && next === '%') {
          pctTok = clean + '%';
          break;
        }
      }
    }

    // Secondary fallback: known class patterns
    if (!lastTok || !changeTok || !pctTok) {
      const alt = await page.evaluate(() => {
        const norm = (s) => (s ?? '').replace(/\u2212/g, '-').trim();
        const pick = (sels) => {
          for (const sel of sels) {
            const el = document.querySelector(sel);
            if (el) {
              const t = norm(el.textContent);
              if (t) return t;
            }
          }
          return null;
        };
        const last = pick([
          '[data-qa="quote-price"]',
          '[data-qa="symbol-last"]',
          'span[class*="last"]',
          'div[class*="last"]',
        ]);
        const ch = pick([
          '[data-qa="quote-change"]',
          'span[class*="change"]',
          'div[class*="change"]',
        ]);
        const pct = pick([
          '[data-qa="quote-change-percent"]',
          'span[class*="percent"]',
          'div[class*="percent"]',
        ]);
        return { last, ch, pct };
      });
      if (!lastTok && alt.last) lastTok = alt.last;
      if (!changeTok && alt.ch) changeTok = alt.ch;
      if (!pctTok && alt.pct) pctTok = alt.pct;
    }

    result.last = toFloatOrNull(lastTok);
    result.change = toFloatOrNull(changeTok);
    result.change_pct = toFloatOrNull(pctTok);
  } catch {
    // leave nulls
  }

  return result;
}

async function main() {
  const ts = new Date().toISOString();
  const payload = {
    ts,
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };

  await fs.mkdir(path.dirname(OUT_PATH), { recursive: true });
  await fs.mkdir(PROFILE_DIR, { recursive: true });

  const context = await chromium.launchPersistentContext(PROFILE_DIR, {
    headless: true,
    viewport: { width: 1400, height: 900 },
    locale: 'en-US',
    timezoneId: 'UTC',
  });

  try {
    for (const [sym, url] of Object.entries(URLS)) {
      const page = await context.newPage();
      try {
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
        payload.symbols[sym] = await extractForSymbol(page, sym);
      } catch {
        // keep nulls
      } finally {
        await page.close().catch(() => {});
      }
    }
  } finally {
    await context.close().catch(() => {});
  }

  await fs.writeFile(OUT_PATH, JSON.stringify(payload, null, 2) + '\n', 'utf8');
}

main().catch(async () => {
  const ts = new Date().toISOString();
  const payload = {
    ts,
    source: 'tradingview',
    symbols: {
      DXY: { last: null, change: null, change_pct: null },
      VIX: { last: null, change: null, change_pct: null },
    },
  };
  await fs.mkdir(path.dirname(OUT_PATH), { recursive: true });
  await fs.writeFile(OUT_PATH, JSON.stringify(payload, null, 2) + '\n', 'utf8');
  process.exit(0);
});
