const { chromium } = require('playwright');

function normMinus(s){return (s??'').replace(/\u2212/g,'-');}
function isNumericLike(s){return /^[+-]?\d/.test(normMinus(String(s)).trim());}
function isPercentLike(s){const t=normMinus(String(s)).trim();return /%/.test(t)&&/^[+-]?\d/.test(t);}

(async()=>{
  const browser=await chromium.launch({headless:true});
  const page=await browser.newPage({viewport:{width:1400,height:900}});
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(8000);
  const list = await page.evaluate(() => {
    function isVisibleTextNode(n) {
      const el = n.parentElement;
      if (!el) return false;
      const style = window.getComputedStyle(el);
      if (style.visibility === 'hidden' || style.display === 'none') return false;
      const rects = el.getClientRects();
      return rects && rects.length > 0;
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const out = [];
    let node;
    while ((node = walker.nextNode())) {
      const t = (node.nodeValue || '').replace(/\s+/g, ' ').trim();
      if (!t) continue;
      if (!isVisibleTextNode(node)) continue;
      out.push(t);
      if (out.length > 5000) break;
    }
    return out;
  });

  const idx=list.findIndex(x=>x==='DXY');
  console.log('idx',idx);
  const after=list.slice(idx+1, idx+15);
  console.log('after', after);
  console.log('numeric flags', after.map(x=>({x, num:isNumericLike(x), pct:isPercentLike(x)})));

  await browser.close();
})();
