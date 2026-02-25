import { chromium } from 'playwright';
const PROFILE_DIR = 'C:\\Users\\svmal\\clawd\\browser_profiles\\clawd';
const ctx=await chromium.launchPersistentContext(PROFILE_DIR,{headless:true,viewport:{width:1400,height:900}});
const page=await ctx.newPage();
await page.goto('https://www.tradingview.com/symbols/TVC-DXY/',{waitUntil:'domcontentloaded',timeout:60000});
await page.waitForTimeout(2000);
const bigText=await page.evaluate(()=>{
  const norm=(s)=> (s??'').replace(/\u2212/g,'-');
  const nodes=Array.from(document.querySelectorAll('span,div'))
    .filter(el=>{const r=el.getBoundingClientRect(); if(r.top<0||r.top>800) return false; if(r.width<2||r.height<2) return false; const st=getComputedStyle(el); if(st.display==='none'||st.visibility==='hidden') return false; const t=norm(el.textContent).trim(); return t.length>0;})
    .slice(0,500);
  return norm(nodes.map(n=>n.textContent).join(' '));
});
const re=/open[^0-9]*([0-9.,]+)[\s\S]{0,80}?([\-+]\d[0-9.,]*)[\s\S]{0,40}?([\-+]\d[0-9.,]*)%/i;
const m=bigText.match(re);
console.log('match?',!!m);
if(m) console.log(m[0], m[1], m[2], m[3]);
else {
  const idx=bigText.toLowerCase().indexOf('open');
  console.log('open idx',idx);
  console.log(bigText.slice(Math.max(0,idx-50), idx+150));
}
await page.close();
await ctx.close();
