const { chromium } = require('playwright');
(async()=>{
  const browser=await chromium.launch({headless:true});
  const page=await browser.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForTimeout(5000);
  const info=await page.evaluate(()=>{
    const d = window.__NEXT_DATA__;
    return {
      hasNext: !!d,
      topKeys: d ? Object.keys(d) : null,
      pagePropsKeys: d?.props?.pageProps ? Object.keys(d.props.pageProps) : null,
      pageProps: d?.props?.pageProps || null,
    };
  });
  console.log('hasNext', info.hasNext);
  console.log('topKeys', info.topKeys);
  console.log('pagePropsKeys', info.pagePropsKeys);
  // attempt to locate any quote-like object
  const quote = info.pageProps?.initialState?.quote || info.pageProps?.initialState?.quotes || info.pageProps?.quote || null;
  console.log('quoteCandidateType', quote && typeof quote);
  console.log('pageProps snippet', JSON.stringify(info.pageProps).slice(0,1200));
  await browser.close();
})();
