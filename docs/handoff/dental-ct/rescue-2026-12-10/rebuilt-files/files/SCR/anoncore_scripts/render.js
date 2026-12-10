const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 390, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push('pageerror: ' + e.message));
  p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 120)); });
  await p.goto('file:///home/claude/dental_os/packages/dental-ct/tools/dicom-anonymizer.html', { waitUntil: 'load', timeout: 20000 }).catch(e => errs.push('goto: ' + e.message.slice(0, 80)));
  const txt = await p.evaluate(() => document.body.innerText.slice(0, 900));
  const anon = await p.evaluate(() => typeof AnonCore === 'object' && AnonCore.UID_TAGS.length);
  console.log(txt); console.log('AnonCore UID_TAGS', anon); console.log(errs.join('\n'));
  await p.screenshot({ path: 'page_mobile.png', fullPage: false });
  await b.close();
})();
