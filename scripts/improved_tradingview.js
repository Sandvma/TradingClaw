const fs = require('fs');
const { chromium } = require('playwright');

// Function to normalize and parse numbers (handle minus signs and commas)
function parseNumber(str) {
  if (!str) return null;
  // Replace special minus signs with regular minus
  const normalized = str.toString().replace(/[−–]/g, '-').trim();
  // Remove commas and extract the first numeric sequence
  const numStr = normalized.replace(/,/g, '').match(/[-+]?[0-9]*\.?[0-9]+/);
  return numStr ? parseFloat(numStr[0]) : null;
}

async function captureTradingViewData() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  
  const urls = {
    'DXY': 'https://www.tradingview.com/symbols/TVC-DXY/',
    'VIX': 'https://www.tradingview.com/symbols/CBOE-VIX/'
  };
  
  const results = {
    ts: new Date().toISOString(),
    source: 'tradingview',
    symbols: {}
  };
  
  for (const [symbol, url] of Object.entries(urls)) {
    try {
      const page = await context.newPage();
      console.log(`Navigating to ${url}`);
      await page.goto(url, { waitUntil: 'domcontentloaded' });
      
      // Wait for the page to load
      await page.waitForTimeout(3000);
      
      // Extract data using evaluate
      const data = await page.evaluate(() => {
        // Look for the price information in the header
        // Try multiple selector strategies
        
        // Strategy 1: Look for the main price display
        let last = null;
        let change = null;
        let change_pct = null;
        
        // Find elements containing price info
        const priceSelectors = [
          '[data-test-id="current-price"]',
          '.tv-symbol-price-quote__value',
          '.tv-text--size_xxxxl',
          '.tv-symbol-header__price-text',
          '.js-symbol-last',
          '.last-current-price'
        ];
        
        for (const selector of priceSelectors) {
          const el = document.querySelector(selector);
          if (el && !isNaN(parseFloat(el.textContent))) {
            last = parseFloat(el.textContent.replace(/,/g, '').match(/[-+]?[0-9]*\.?[0-9]+/)?.[0]);
            if (last !== undefined && last !== null) break;
          }
        }
        
        // If we didn't find it with specific selectors, try a general approach
        if (last === null) {
          // Look for the first numeric value in the header area
          const header = document.querySelector('.tv-symbol-header');
          if (header) {
            const allTexts = Array.from(header.querySelectorAll('*')).map(el => el.textContent).join(' ');
            const nums = allTexts.match(/[\d.,]+\.\d+/g) || allTexts.match(/\d+\.\d+/g);
            if (nums && nums.length > 0) {
              last = parseFloat(nums[0].replace(/,/g, ''));
            }
          }
        }
        
        // Look for change values
        const changeSelectors = [
          '.tv-symbol-header-quote__change-value',
          '.tv-change-formatted',
          '.js-symbol-change',
          '[data-testid="change-value"]',
          '.change-value'
        ];
        
        for (const selector of changeSelectors) {
          const el = document.querySelector(selector);
          if (el && el.textContent) {
            change = parseFloat(el.textContent.replace(/[−–]/g, '-').replace(/,/g, '').match(/[-+]?[0-9]*\.?[0-9]+/)?.[0]);
            
            // Look for percentage in adjacent elements
            const percentSelectors = [
              '.tv-symbol-header-quote__change-percent',
              '.tv-change-percent',
              '[data-testid="change-percent"]',
              '.change-percent'
            ];
            
            for (const pctSelector of percentSelectors) {
              const pctEl = document.querySelector(pctSelector) || el.parentElement?.querySelector(pctSelector);
              if (pctEl && pctEl.textContent) {
                change_pct = parseFloat(pctEl.textContent.replace(/[−–]/g, '-').replace(/%/g, '').match(/[-+]?[0-9]*\.?[0-9]+/)?.[0]);
                if (change_pct !== undefined && change_pct !== null) break;
              }
            }
            
            if (change !== undefined && change !== null) break;
          }
        }
        
        // If still no change found, look for patterns in the header
        if (change === null) {
          const header = document.querySelector('.tv-symbol-header');
          if (header) {
            const text = header.innerText || header.textContent;
            // Look for patterns like "+0.12" or "-0.12" after finding the price
            const priceRegex = new RegExp(`${last}[.,\\d]*`);
            const priceMatch = text.match(priceRegex);
            if (priceMatch) {
              const remainingText = text.substring(priceMatch.index + priceMatch[0].length);
              const changeMatch = remainingText.match(/([+-−–]\s*[.,\d]+)/);
              if (changeMatch) {
                change = parseNumber(changeMatch[1]);
                
                // Look for percentage
                const pctMatch = remainingText.substring(changeMatch.index + changeMatch[0].length).match(/([+-−–]?\s*[.,\d]+%)/);
                if (pctMatch) {
                  change_pct = parseNumber(pctMatch[1].replace('%', ''));
                }
              }
            }
          }
        }
        
        return { last, change, change_pct };
      });
      
      results.symbols[symbol] = data;
      console.log(`${symbol} data:`, data);
      await page.close();
    } catch (error) {
      console.error(`Error capturing ${symbol}:`, error);
      results.symbols[symbol] = { last: null, change: null, change_pct: null };
    }
  }
  
  await browser.close();
  
  // Ensure logs directory exists
  const logDir = 'C:\\\\Users\\\\svmal\\\\clawd\\\\logs';
  if (!fs.existsSync(logDir)) {
    fs.mkdirSync(logDir, { recursive: true });
  }
  
  // Write to file
  const filePath = 'C:\\\\Users\\\\svmal\\\\clawd\\\\logs\\\\tradingview_pulse.json';
  fs.writeFileSync(filePath, JSON.stringify(results, null, 2));
  console.log('TradingView pulse data written to file:', filePath);
  console.log(JSON.stringify(results, null, 2));
}

// Helper function to parse numbers
function parseNumber(str) {
  if (!str) return null;
  // Replace special minus signs with regular minus
  const normalized = str.toString().replace(/[−–]/g, '-').trim();
  // Remove commas and extract the first numeric sequence
  const numStr = normalized.replace(/,/g, '').match(/[-+]?[0-9]*\.?[0-9]+/);
  return numStr ? parseFloat(numStr[0]) : null;
}

captureTradingViewData().catch(console.error);