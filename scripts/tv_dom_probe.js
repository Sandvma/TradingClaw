const { chromium } = require('playwright');

(async () => {
  const url = process.argv[2];
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(8000);

  console.log('title:', await page.title());

  const dataFields = await page.evaluate(() => {
    const els = Array.from(document.querySelectorAll('[data-field]'));
    return els.slice(0, 80).map(e => ({
      field: e.getAttribute('data-field'),
      text: (e.textContent || '').trim(),
      tag: e.tagName,
      cls: e.className,
    }));
  });
  console.log('data-field count sample:', dataFields.length);
  console.log(dataFields.filter(x => x.text).slice(0, 30));

  const bodyText = await page.evaluate(() => (document.body && document.body.innerText ? document.body.innerText : ''));
  console.log('bodyText head:', bodyText.replace(/\s+/g, ' ').slice(0, 500));

  await browser.close();
})();
