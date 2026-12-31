import {verifyLegacyLoading} from './verify_loading.mjs';
import {chromium} from 'playwright-core';
import { createServer } from 'vite';
import { preview } from '../static-server.mjs';
import fs from 'node:fs';import path from 'node:path';import os from 'node:os';import assert from 'node:assert/strict';
const i=process.argv.indexOf('--out'),out=i<0?fs.mkdtempSync(path.join(os.tmpdir(),'namcha-browser-')):path.resolve(process.argv[i+1]);fs.mkdirSync(out,{recursive:true});
const chrome=process.env.CHROME||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].find(fs.existsSync);if(!chrome)throw Error('Set CHROME');
let server,browser;const errors=[],external=[],results=[],boundaryChecks=[],denseChecks=[],resizeChecks=[];
try{
 const dev=process.argv.includes('--dev');server=dev?await createServer({server:{host:'127.0.0.1',port:0},logLevel:'silent'}):await preview({preview:{host:'127.0.0.1',port:0},logLevel:'silent'});if(dev)await server.listen();
 const origin=`http://127.0.0.1:${server.httpServer.address().port}`;
 browser=await chromium.launch({executablePath:chrome,headless:true});
 const page=await browser.newPage({viewport:{width:1366,height:768},deviceScaleFactor:1,hasTouch:true});page.setDefaultTimeout(10000);
 page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('response',r=>{if(r.status()>=400)errors.push(`${r.status()} ${r.url()}`);});
 await page.route('**/*',r=>{if(new URL(r.request().url()).origin!==origin){external.push(r.request().url());return r.abort();}return r.continue();});
 await page.goto(origin+'/namcha.html?mode=eyes');await page.waitForFunction(()=>window.namcha?.ready);await page.evaluate(()=>document.fonts.ready);
 async function checkBoundaries(id,viewport){
  const boxes=await page.evaluate(()=>{
   const rect=e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height};};
   return {target:rect(document.querySelector('#overlay .target')),labels:[...document.querySelectorAll('#angle-labels span')].map(rect),floats:[...document.querySelectorAll('#surface-note,.scene-head,.scene-foot')].map(rect),texts:[...document.querySelectorAll('#angle-labels span')].map(e=>e.textContent)};
  });
  const overlap=(a,b)=>Math.min(a.right,b.right)>Math.max(a.x,b.x)&&Math.min(a.bottom,b.bottom)>Math.max(a.y,b.y);
  for(const f of [...boxes.floats,...boxes.labels])assert.equal(overlap(boxes.target,f),false,JSON.stringify({id,viewport,boxes}));
  for(const label of boxes.labels)for(const f of boxes.floats)assert.equal(overlap(label,f),false,JSON.stringify({id,viewport,boxes}));
  if(boxes.labels.length===2)assert.equal(overlap(...boxes.labels),false);
  const station=await page.evaluate(()=>namcha.snapshot().station);assert.ok(boxes.texts[0].includes(station.target_angle_deg.toFixed(2)));
  if(!station.visible)assert.ok(boxes.texts[1].includes(station.central_skyline_deg.toFixed(2)));
  boundaryChecks.push({id,viewport,boxes});
 }
 // Resize without switching eyes or modes: SVG units and hit targets must remain CSS pixels.
 await page.locator('#mountain').focus();await page.keyboard.press('Enter');
 const mountain=await page.locator('#mountain').boundingBox();await page.locator('#mountain').click({position:{x:mountain.width/2,y:mountain.height*.9}});
 const retained=await page.evaluate(()=>namcha.snapshot());assert.ok(retained.selected);
 for(const viewport of [{width:1920,height:1080},{width:1560,height:900},{width:1366,height:768},{width:390,height:844},{width:844,height:390},{width:320,height:740},{width:768,height:1024},{width:1366,height:768}]){
  await page.setViewportSize(viewport);
  await page.waitForFunction(()=>{const c=document.querySelector('#curve'),b=c.getBoundingClientRect(),v=c.viewBox.baseVal;return Math.abs(b.width-v.width)<.05&&Math.abs(b.height-v.height)<.05;});
  await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
  const reading=await page.evaluate(()=>{
   const rect=e=>e.getBoundingClientRect().toJSON(),scale=document.querySelector('#overlay .angle-scale'),curve=document.querySelector('#curve');
   return {stage:rect(document.querySelector('#stage')),scale:rect(scale),bar:rect(scale.querySelector('path')),backing:getComputedStyle(scale.querySelector('rect')).fill,curve:rect(curve),viewBox:curve.getAttribute('viewBox'),map:rect(document.querySelector('#map-overlay')),mapLabels:[...document.querySelectorAll('#map-overlay text')].map(e=>({text:e.textContent,...rect(e)})),snapshot:namcha.snapshot()};
  });
  assert.equal(reading.snapshot.id,retained.id);assert.equal(reading.snapshot.mode,retained.mode);assert.deepEqual(reading.snapshot.selected,retained.selected);
  assert.ok(reading.scale.x>=reading.stage.x&&reading.scale.right<=reading.stage.right-4,JSON.stringify(reading));
  assert.ok(Math.abs(reading.bar.width-reading.stage.width*5/60)<.1,'5° uses the original 60° projection');
  assert.equal(reading.backing,'rgb(231, 238, 227)');
  for(const label of reading.mapLabels)assert.ok(label.x>=reading.map.x&&label.right<=reading.map.right,JSON.stringify(label));
  await page.locator('#curve .cluster-hit').focus();await page.keyboard.press('Enter');
  await page.locator('#close-choices').focus();await page.keyboard.press('Enter');
  const focus=await page.evaluate(()=>{const hit=document.querySelector('#curve .cluster-hit'),label=document.querySelector('#curve .curve-label');return{active:document.activeElement===hit,hit:hit.getBoundingClientRect().toJSON(),label:label.getBoundingClientRect().toJSON()};});
  assert.equal(focus.active,true);assert.ok(focus.hit.top-focus.label.bottom>=6,JSON.stringify(focus));
  resizeChecks.push({viewport,...reading,focus,retained:{id:reading.snapshot.id,mode:reading.snapshot.mode,selected:reading.snapshot.selected},snapshot:undefined});
  if([1920,390].includes(viewport.width))await page.screenshot({path:path.join(out,`${viewport.width}-readouts.jpg`),type:'jpeg',quality:84,fullPage:viewport.width<600});
 }
 // Redraw must retain the focused trigger after a viewport change.
 await page.setViewportSize({width:390,height:844});await page.waitForFunction(()=>document.activeElement?.matches('#curve .cluster-hit')&&document.querySelector('#curve').viewBox.baseVal.width===358);
 await page.keyboard.press('Enter');assert.equal(await page.locator('#curve-choices').isVisible(),true);await page.keyboard.press('Space');
 assert.equal(await page.evaluate(()=>document.activeElement?.dataset.id),'max_line');
 await page.locator('#close-choices').click();
 const ids=['max_line','terrain_low_40km','max_stencil','west_8_12km'];
 for(const viewport of [{width:1366,height:768},{width:390,height:844},{width:320,height:740},{width:834,height:1112}]){
  await page.setViewportSize(viewport);
  for(const id of ids){await page.locator(`#stations [data-id="${id}"]`)[viewport.width<600?'tap':'click']();await page.waitForFunction(id=>namcha.snapshot().id===id,id);await page.evaluate(()=>new Promise(r=>requestAnimationFrame(r)));
   const snap=await page.evaluate(()=>namcha.snapshot());assert.equal(snap.station.eye_m,2);assert.equal(snap.projection.offset_deg[1],30);assert.ok((await page.locator('#drop').textContent()).includes(snap.station.drop_m.toLocaleString('zh-CN',{minimumFractionDigits:1,maximumFractionDigits:1})));
   const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);assert.equal(overflow,false);const view=await page.locator('#stage').boundingBox();assert.ok(15+view.height/view.width*30<=36.01);assert.ok(15-view.height/view.width*30>=-12.01);
   if(viewport.width>1000){const rects=await page.evaluate(()=>['#stage','#curve','#stations','#drop'].map(x=>{const b=document.querySelector(x).getBoundingClientRect();return{selector:x,top:b.top,bottom:b.bottom};}));assert.ok(rects.every(v=>v.top>=0&&v.bottom<viewport.height),JSON.stringify(rects));}
   await checkBoundaries(id,viewport);results.push({viewport,id,target_angle_deg:snap.station.target_angle_deg,eye_m:2,visible:snap.station.visible,drop_m:snap.station.drop_m});
   await page.screenshot({path:path.join(out,`${viewport.width}-${id}.jpg`),type:'jpeg',quality:84,fullPage:viewport.width<600});
  }
  await page.locator('#stations [data-id="max_line"]').click();await page.locator('#perturb').click();await checkBoundaries('north30',viewport);await page.screenshot({path:path.join(out,`${viewport.width}-north30.jpg`),type:'jpeg',quality:84,fullPage:viewport.width<600});
  for(const mode of ['band','radius']){
   await page.locator('#'+mode).click();
   for(const id of ['max_line','max_stencil','legacy_false','north30']){
    await page.locator('#stations [data-id="west_8_12km"]').click();
    if(await page.locator('#close-choices').isVisible())await page.locator('#close-choices').click();
    await page.locator('#curve').scrollIntoViewIfNeeded();
    const r=await page.locator(`#curve [data-anchor="${id}"]`).boundingBox();
    // Real browser coordinates at the unshifted glyph centre, not locator click dispatch.
    const x=r.x+r.width/2,y=r.y+r.height/2;
    if(viewport.width<600)await page.touchscreen.tap(x,y);else await page.mouse.click(x,y);
    assert.equal(await page.evaluate(()=>namcha.snapshot().id),'west_8_12km');assert.equal(await page.locator('#curve-choices').isVisible(),true);
    if(viewport.width===390&&mode==='band'&&id==='north30')await page.screenshot({path:path.join(out,'390-dense-chooser.jpg'),type:'jpeg',quality:84});
    await page.locator(`#curve-choices [data-id="${id}"]`)[viewport.width<600?'tap':'click']();assert.equal(await page.evaluate(()=>namcha.snapshot().id),id);
    assert.equal(await page.locator(`#curve-choices [data-id="${id}"]`).getAttribute('aria-pressed'),'true');
    denseChecks.push({viewport,mode,anchor:id,x,y,resolved:id});
   }
  }
  await page.locator('#close-choices').click();await page.locator('#band').click();
 }
 await page.setViewportSize({width:1366,height:768});await page.locator('#stations [data-id="max_line"]').click();await page.locator('#perturb').click();assert.equal(await page.evaluate(()=>namcha.snapshot().id),'north30');assert.match(await page.locator('#status').textContent(),/遮挡/);assert.match(await page.locator('#scene-bearing').textContent(),/眼高 1/);await page.screenshot({path:path.join(out,'1366-north30.jpg'),type:'jpeg',quality:84});await page.locator('#perturb').click();assert.equal(await page.evaluate(()=>namcha.snapshot().id),'max_line');
 await page.locator('#stations [data-id="max_line"]').focus();await page.keyboard.press('ArrowDown');assert.equal(await page.evaluate(()=>namcha.snapshot().id),'max_stencil');
 await page.locator('#radius').click();assert.equal(await page.evaluate(()=>namcha.snapshot().mode),'radius');assert.match(await page.locator('#curve-note').textContent(),/累计不下降/);await page.locator('#band').click();
 await page.locator('#curve [data-id="west_8_12km"]').click();assert.equal(await page.evaluate(()=>namcha.snapshot().id),'west_8_12km');
 await page.locator('#map-overlay [data-id="terrain_low_40km"]').click();assert.equal(await page.evaluate(()=>namcha.snapshot().id),'terrain_low_40km');
 await page.locator('#mountain').click({position:{x:230,y:280}});assert.ok(await page.evaluate(()=>namcha.snapshot().selected));assert.match(await page.locator('#surface-note').textContent(),/代表样点/);
 await page.locator('#mountain').focus();await page.keyboard.press('Enter');assert.ok(await page.evaluate(()=>namcha.snapshot().selected));
 await page.locator('#marks').click();assert.equal(await page.evaluate(()=>namcha.snapshot().marks),false);await page.locator('#marks').click();
 await page.locator('#negative').click();assert.equal(await page.evaluate(()=>namcha.snapshot().id),'legacy_false');assert.match(await page.locator('#story').textContent(),/0.405/);
 await page.locator('a[href="#method"]').click();assert.ok(await page.locator('#profile').isVisible());
 await page.locator('.site-brand').click();await page.waitForURL(origin+'/');assert.ok(await page.locator('main').isVisible());
 await page.goto(origin+'/namcha.html?mode=eyes');await page.waitForFunction(()=>window.namcha?.ready);
 const loadingChecks=await verifyLegacyLoading(browser,origin,out);
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify({browser:await browser.version(),mode:dev?'development':'production',results,boundaryChecks,denseChecks,resizeChecks,loadingChecks,errors,external,checks:['four eyes desktop and mobile','same projection','first-screen desktop co-visibility','curve and map input','keyboard input','north30 eye1 negative','surface selection and projection','marks toggle','near-peak negative','method anchor']},null,2)+'\n');console.log(`Verified ${results.length} views and interaction paths; ${out}`);
}finally{await browser?.close();server?.httpServer?.closeAllConnections();await server?.close();}
