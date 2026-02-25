const { chromium } = require('playwright');
(async()=>{
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();
  await page.goto('https://www.tradingview.com/symbols/TVC-DXY/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(6000);
  const title = await page.title();
  const h1 = await page.locator('h1').first().textContent().catch(()=>null);
  const htmlSnip = await page.content();
  console.log('title:', title);
  console.log('h1:', h1);
  console.log('has captcha words:', /captcha|robot|verify/i.test(htmlSnip));
  console.log('url now:', page.url());
  await browser.close();
})();
