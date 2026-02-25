from playwright.sync_api import sync_playwright

URL='https://www.tradingview.com/symbols/TVC-DXY/'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1280,'height':800})
    page.goto(URL, wait_until='domcontentloaded', timeout=60000)
    page.wait_for_timeout(10000)

    names = page.evaluate('''() => {
      const els=[...document.querySelectorAll('[data-name]')];
      const set=new Set();
      for (const e of els) {
        const v=e.getAttribute('data-name');
        if (v && v.toLowerCase().includes('header')) set.add(v);
      }
      return [...set].slice(0,200);
    }''')
    print('data-name header-like', names)

    # try common quote selectors
    candidates = [
      '[data-qa="symbol-last"]',
      '[data-qa="symbol-header"]',
      '[data-name="header-quote"]',
      '[data-name="symbol-header"]',
      'header',
    ]
    for sel in candidates:
      try:
        n=page.locator(sel).count()
      except Exception as e:
        n='ERR'
      print('sel',sel,'count',n)

    # find the first element containing 'DXY' and show its ancestor text
    txt = page.evaluate('''() => {
      function visible(el){
        const r=el.getBoundingClientRect();
        return r.width>0 && r.height>0;
      }
      const target=[...document.querySelectorAll('*')].find(e => e.textContent && e.textContent.trim()==='DXY' && visible(e));
      if (!target) return null;
      let cur=target;
      for (let i=0;i<6;i++){
        if (!cur) break;
        if (cur.tagName==='HEADER') break;
        cur=cur.parentElement;
      }
      const root=cur || target.parentElement;
      return root ? root.innerText.slice(0,500) : null;
    }''')
    if isinstance(txt, str):
        txt = txt.replace('\u2212','-')
    print('ancestor text', repr(txt))

    browser.close()
