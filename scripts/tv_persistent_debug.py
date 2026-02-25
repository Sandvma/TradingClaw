import asyncio, json, os
from playwright.async_api import async_playwright

async def run():
  user_data_dir = os.path.join(r"C:\Users\svmal\clawd", ".browser", "clawd")
  os.makedirs(user_data_dir, exist_ok=True)
  async with async_playwright() as p:
    ctx = await p.chromium.launch_persistent_context(
      user_data_dir=user_data_dir,
      headless=False,
      viewport={"width":1280,"height":800},
      user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
      args=['--disable-blink-features=AutomationControlled'],
    )
    page = await ctx.new_page()
    await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', wait_until='domcontentloaded', timeout=60000)
    await page.wait_for_timeout(12000)
    res = await page.evaluate("""(sym) => {
      const divs = Array.from(document.querySelectorAll('div[class*="quote" i]'));
      const best = divs.find(d => (d.innerText||'').trim().startsWith(sym + "\\n"))
                || divs.find(d => (d.innerText||'').includes("\\n"+sym+"\\n"))
                || null;
      if (!best) return {found:false, divCount:divs.length, sample: divs.slice(0,5).map(d=>d.className)};
      return {found:true, divCount:divs.length, className: best.className, lines:(best.innerText||'').split(/\\r?\\n/).map(s=>s.trim()).filter(Boolean)};
    }""", 'DXY')
    with open(r"C:\Users\svmal\clawd\logs\tv_persistent_debug.json","w",encoding="utf-8") as f:
      json.dump(res,f,ensure_ascii=False,indent=2)
    await ctx.close()

asyncio.run(run())
