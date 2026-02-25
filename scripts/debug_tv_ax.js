const { chromium } = require('playwright');
(async()=>{
  const url=process.argv[2];
  const label=process.argv[3];
  const ctx=await chromium.launchPersistentContext('C:\\Users\\svmal\\clawd\\browser_profiles\\clawd',{headless:true,viewport:{width:1280,height:720}});
  const page=await ctx.newPage();
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(5000);
  const ax=await page.accessibility.snapshot({interestingOnly:false});
  function flat(n,out=[]){if(!n)return out; if(n.role==='StaticText'&&n.name&&n.name.trim()) out.push(n.name.trim()); if(n.children) for(const c of n.children) flat(c,out); return out;}
  const t=flat(ax);
  console.log('count',t.length);
  const re=new RegExp(label,'i');
  const idx=t.findIndex(x=>re.test(x));
  console.log('label idx',idx,'token',idx>=0?t[idx]:null);
  console.log('around', idx>=0 ? t.slice(Math.max(0,idx-10), idx+30) : t.slice(0,80));
  await page.close();
  await ctx.close();
})();
