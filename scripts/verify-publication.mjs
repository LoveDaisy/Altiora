import { chromium } from 'playwright-core';
import { staticServer } from './static-server.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
const i=process.argv.indexOf('--out'),out=path.resolve(process.argv[i+1]);fs.mkdirSync(out,{recursive:true});
const chrome=process.env.CHROME||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].find(fs.existsSync);
assert.ok(chrome,'Set CHROME');
const server=await staticServer(),origin=`http://127.0.0.1:${server.httpServer.address().port}`;
let browser;const checks=[],errors=[];
try{
 browser=await chromium.launch({executablePath:chrome,headless:true,args:['--enable-unsafe-swiftshader']});
 const context=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
 const contract=JSON.parse(fs.readFileSync('public/article-links.json'));
 // This verifies navigation to the contract, never pretends the article site is live.
 await context.route('https://wonderloom.space/**',r=>r.fulfill({status:200,contentType:'text/html',body:'<title>Article integration contract probe</title>'}));
 for(const [mountain,config] of Object.entries(contract.experiments)){
  await page.goto(origin+config.route);
  await page.waitForFunction(id=>id==='meili'?!!window.experiment:id==='gongga'?!!window.gongga?.snapshot():!!window.namchaParallax?.snapshot().ready,mountain);
  await page.locator('.reading-jump').tap();await page.waitForURL(url=>url.hash==='#reading');assert.equal(new URL(page.url()).hash,'#reading');
  assert.equal(await page.locator('#reading').isVisible(),true);
  const links=await page.locator('[data-article-return]').evaluateAll(list=>list.map(a=>a.href));
  assert.deepEqual(links,config.links.map(([id,anchor])=>contract.articles.find(a=>a.id===id).url+'#'+anchor));
  await page.screenshot({path:path.join(out,mountain+'-reading.png'),fullPage:false});
  const target=links[0];await Promise.all([page.waitForURL(target),page.locator('[data-article-return]').first().tap()]);assert.equal(page.url(),target);
  await page.goBack();
  await Promise.all([page.waitForURL(origin+'/method.html#'+config.method),page.locator(`#reading a[href="/method.html#${config.method}"]`).tap()]);
  assert.equal(page.url(),origin+'/method.html#'+config.method);
  assert.equal(await page.locator('#'+config.method).isVisible(),true);
  const returnRoute=mountain==='namcha'?'/namcha.html?mode=parallax':config.route;
  await Promise.all([page.waitForURL(origin+returnRoute),page.locator(`#${config.method} a[href="${config.route}"]`).first().tap()]);
  assert.equal(page.url(),origin+returnRoute);checks.push({mountain,articleURLs:links,articleClick:'intercepted contract destination',methodReturn:config.route});
 }
 for(const mode of ['local','wall']){
  await page.goto(origin+'/method.html#meili');await page.locator(`#meili a[href="/?mode=${mode}"]`).tap();
  await page.waitForFunction(mode=>window.experiment?.mode===mode,mode);checks.push({meiliEntryMode:mode});
 }
 await page.goto(origin+'/namcha.html?mode=eyes');await page.waitForFunction(()=>window.namcha?.ready);
 const files=['/namcha/map.bin.gz','/namcha/max_line.bin.gz','/namcha-track/s06.bin.gz','/gongga/station-+175.bin'];
 for(const file of files){
  const response=await page.request.get(origin+file);assert.equal(response.status(),200);assert.equal(response.headers()['content-encoding'],undefined);
  const bytes=await response.body();assert.equal(bytes[0],31);assert.equal(bytes[1],139);
  assert.equal(createHash('sha256').update(bytes).digest('hex'),createHash('sha256').update(fs.readFileSync('dist'+file)).digest('hex'));
  const raw=await page.evaluate(async file=>{const r=await fetch(file);const bytes=await r.arrayBuffer();const raw=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();return raw.byteLength;},file);
  assert.ok(raw>0);checks.push({file,contentEncoding:null,compressedBytes:bytes.length,rawBytes:raw,browserDecompression:true});
 }
 assert.deepEqual(errors,[]);fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify({passed:true,browser:await browser.version(),host:'ordinary static HTTP without Vite plugins',articleSiteStatus:'intercepted local contract probe; no remote availability assertion',checks,errors},null,2)+'\n');
 console.log('PASS article/method round trips, mode deep links and identity gzip browser decompression');
}finally{await browser?.close();await server.close();}
