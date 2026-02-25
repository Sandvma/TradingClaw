import asyncio, json, os, re
from playwright.async_api import async_playwright

NUM_RE = re.compile(r"^[\-\+−]?\d+(?:\.\d+)?$")
PCT_RE = re.compile(r"^[\-\+−]?\d+(?:\.\d+)?%$")

def clean_token(t: str) -> str:
    t = (t or "").strip()
    return t.replace(",", "").replace("\u202f", "").replace("\u00a0", "").replace(" ", "")

def norm_minus(s: str) -> str:
    return s.replace('−','-')

def try_float(s):
    try: return float(norm_minus(s))
    except: return None

def try_pct(s):
    try: return float(norm_minus(s).replace('%',''))
    except: return None

async def extract(sym, url):
    user_data_dir = os.path.join(r"C:\Users\svmal\clawd", ".browser", "clawd")
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            user_data_dir=user_data_dir,
            headless=False,
            viewport={"width":1280,"height":800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = await ctx.new_page()
        await page.goto(url, wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_timeout(12000)
        lines = await page.evaluate("""(sym) => {
          const divs = Array.from(document.querySelectorAll('div[class*="quote" i]'));
          const best = divs.find(d => (d.innerText||'').trim().startsWith(sym + "\\n"))
                    || divs.find(d => (d.innerText||'').includes("\\n"+sym+"\\n"))
                    || null;
          if (!best) return null;
          return (best.innerText||'').split(/\\r?\\n/).map(s=>s.trim()).filter(Boolean);
        }""", sym)
        await ctx.close()
    tokens=[clean_token(x) for x in (lines or [])]
    idx = (lines or []).index(sym) if lines and sym in lines else 0
    last_s=change_s=pct_s=None
    for raw in (lines or [])[idx+1:]:
        tok=clean_token(raw)
        if last_s is None and NUM_RE.match(tok):
            last_s=tok; continue
        if last_s is not None and change_s is None and NUM_RE.match(tok):
            change_s=tok; continue
        if last_s is not None and change_s is not None and PCT_RE.match(tok):
            pct_s=tok; break
    return {
      'lines': lines,
      'tokens': tokens,
      'matches': {'last_raw': last_s, 'change_raw': change_s, 'pct_raw': pct_s},
      'parsed': {'last': try_float(last_s) if last_s else None, 'change': try_float(change_s) if change_s else None, 'change_pct': try_pct(pct_s) if pct_s else None}
    }

async def main():
    res = await extract('DXY','https://www.tradingview.com/symbols/TVC-DXY/')
    with open(r"C:\Users\svmal\clawd\logs\tv_extract_test.json","w",encoding='utf-8') as f:
        json.dump(res,f,ensure_ascii=False,indent=2)

asyncio.run(main())
