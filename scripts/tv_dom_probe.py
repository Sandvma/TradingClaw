import asyncio, re, json
from playwright.async_api import async_playwright

async def probe(url):
  async with async_playwright() as p:
    browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
    page = await browser.new_page(viewport={"width":1280,"height":800}, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36')
    await page.goto(url, wait_until='domcontentloaded', timeout=60000)
    await page.wait_for_timeout(12000)

    # Try common quote selectors
    data = await page.evaluate('''() => {
      const selCandidates = [
        'span[class*="last" i]',
        'div[class*="last" i]',
        'span[class*="value" i]',
        'div[class*="value" i]',
        'div[class*="quote" i] span',
        'div[class*="quote" i] div'
      ];
      const out = {};
      for (const sel of selCandidates) {
        const els = Array.from(document.querySelectorAll(sel));
        out[sel] = els.slice(0, 30).map(e => (e.innerText||e.textContent||'').trim()).filter(Boolean);
      }
      // also attempt to find elements with percent sign in text
      const pct = Array.from(document.querySelectorAll('*')).map(e => (e.innerText||'').trim()).filter(t=>t.includes('%')).slice(0,30);
      return {candidates: out, pct};
    }''')
    with open(r"C:\\Users\\svmal\\clawd\\logs\\tv_dom_probe.json","w",encoding="utf-8") as f:
      f.write(json.dumps(data, ensure_ascii=False, indent=2))
    await browser.close()

asyncio.run(probe('https://www.tradingview.com/symbols/TVC-DXY/'))
