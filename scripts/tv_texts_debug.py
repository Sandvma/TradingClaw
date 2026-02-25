import asyncio, json
from playwright.async_api import async_playwright

async def run():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
        page = await browser.new_page(viewport={"width": 1280, "height": 800}, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36')
        await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_timeout(12000)
        res = await page.evaluate("""(sym) => {
          const divs = Array.from(document.querySelectorAll('div[class*="quote" i]'));
          const best = divs.find(d => (d.innerText||'').trim().startsWith(sym + "\\n"))
                    || divs.find(d => (d.innerText||'').includes("\\n"+sym+"\\n"))
                    || null;
          if (!best) return {found:false, divCount:divs.length};
          const spans = Array.from(best.querySelectorAll('span'));
          const t = spans.map(s => (s.innerText||s.textContent||'').trim()).filter(x=>x);
          return {found:true, divCount:divs.length, spanCount:spans.length, texts:t, inner:(best.innerText||'').slice(0,200)};
        }""", "DXY")
        with open(r"C:\Users\svmal\clawd\logs\tv_texts_debug.json", "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        await browser.close()

asyncio.run(run())
