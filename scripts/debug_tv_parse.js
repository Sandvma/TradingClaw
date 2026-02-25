const { chromium } = require('playwright');

function normalizeMinus(s){return (s??'').replace(/\u2212/g,'-');}
function toFloatOrNull(s){if(s==null)return null;const t=normalizeMinus(String(s)).trim();if(!t)return null;const n=parseFloat(t.replace(/,/g,'').replace(/%/g,''));return Number.isFinite(n)?n:null;}

(async()=>{
  const sym=process.argv[2];
  const url=process.argv[3];
  const ctx=await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd',{headless:true,viewport:{width:1280,height:720}});
  const page=await ctx.newPage();
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(8000);
  const headerLine = await page.evaluate((label)=>{
    const root=document.querySelector('header')||document.body;
    const L=String(label||'').toUpperCase();
    const hasLabel=(s)=>new RegExp(`\\b${L}\\b`).test(String(s||'').toUpperCase());
    const norm=(s)=>String(s||'').replace(/\s+/g,' ').trim();
    const fast=['[class*="quote"]','[class*="symbol"]','[data-testid*="quote"]'];
    for(const sel of fast){
      const el=root.querySelector(sel);
      if(!el) continue;
      const t=norm(el.innerText);
      if(t && hasLabel(t) && t.includes('%')) return t;
    }
    return null;
  }, sym);

  console.log('headerLine:', headerLine);
  const normalized = normalizeMinus((headerLine||'').replace(/\s+/g,' ').trim());
  const labelRe = new RegExp(`\\b${sym.toUpperCase()}\\b`, 'i');
  const mLabel = normalized.match(labelRe);
  console.log('mLabel', mLabel && {m0:mLabel[0], idx:mLabel.index});
  const afterLabel = mLabel ? normalized.slice(mLabel.index + mLabel[0].length).trim() : normalized;
  console.log('afterLabel:', afterLabel);
  const nums = Array.from(afterLabel.matchAll(/[-+]?\d+(?:\.\d+)?/g)).map(m => m[0]);
  const pcts = Array.from(afterLabel.matchAll(/[-+]?\d+(?:\.\d+)?%/g)).map(m => m[0]);
  console.log('nums', nums);
  console.log('pcts', pcts);
  console.log('parsed', {last:toFloatOrNull(nums[0]), change:toFloatOrNull(nums[1]), pct:toFloatOrNull(pcts[0])});

  await page.close();
  await ctx.close();
})();
