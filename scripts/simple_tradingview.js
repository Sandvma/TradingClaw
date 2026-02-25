const fs = require('fs');
const { chromium } = require('playwright');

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
      await page.goto(url, { waitUntil: 'networkidle' });
      
      // Wait for some time to allow dynamic content to load
      await page.waitForTimeout(5000);
      
      // Try to find price elements using various selectors
      const data = await page.evaluate(() => {
        // Look for common TradingView price selectors
        const selectors = [
          '.tv-symbol-header__price .tv-text--size-large',
          '.tv-symbol-header__price-first .tv-symbol-price-quote__value',
          '[data-test-id="current-price"]',
          '.js-symbol-last',
          '.last-current-price',
          '.tv-price-value'
        ];
        
        let last = null;
        let change = null;
        let change_pct = null;
        
        // Try to find the price element
        for (const selector of selectors) {
          const priceEl = document.querySelector(selector);
          if (priceEl && priceEl.textContent) {
            const priceText = priceEl.textContent.trim();
            const priceMatch = priceText.match(/[\d,.-]+/);
            if (priceMatch) {
              last = parseFloat(priceMatch[0].replace(/,/g, ''));
              break;
            }
          }
        }
        
        // Look for change and percentage change
        const changeSelectors = ['.tv-symbol-header-quote__change-value', '.js-symbol-change'];
        for (const selector of changeSelectors) {
          const changeEl = document.querySelector(selector);
          if (changeEl && changeEl.textContent) {
            const changeText = changeEl.textContent.trim();
            const changeMatch = changeText.match(/[-−]?[\d,.-]+/);
            if (changeMatch) {
              change = parseFloat(changeMatch[0].replace(/[−–]/g, '-').replace(/,/g, ''));
              
              // Look for the percentage in the next sibling or nearby element
              const percentEl = changeEl.nextElementSibling || 
                               changeEl.parentElement.querySelector('.tv-symbol-header-quote__change-percent') ||
                               document.querySelector('.tv-symbol-header-quote__change-percent');
              
              if (percentEl && percentEl.textContent) {
                const pctText = percentEl.textContent.trim();
                const pctMatch = pctText.match(/[-−]?[\d,.-]+%?/);
                if (pctMatch) {
                  change_pct = parseFloat(pctMatch[0].replace(/[−–]/g, '-').replace(/%/g, ''));
                }
              }
              break;
            }
          }
        }
        
        return { last, change, change_pct };
      });
      
      results.symbols[symbol] = data;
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

captureTradingViewData().catch(console.error);