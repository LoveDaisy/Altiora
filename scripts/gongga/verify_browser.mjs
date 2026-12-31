// npm run build && node scripts/gongga/verify_browser.mjs --out <external evidence>
import { chromium } from 'playwright-core';
import { createServer } from 'vite';
import { preview } from '../static-server.mjs';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';

const flag=process.argv.indexOf('--out');
const out=flag>=0?path.resolve(process.argv[flag+1]):fs.mkdtempSync(path.join(os.tmpdir(),'gongga-browser-'));
fs.mkdirSync(out,{recursive:true});
const scene=JSON.parse(fs.readFileSync('public/gongga/scene.json'));
const chrome=process.env.CHROME||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium','/usr/bin/chromium-browser'].find(fs.existsSync);
if(!chrome)throw Error('Set CHROME to a Chromium executable');
let server,browser,dev;
const errors=[],external=[],report={stations:[],viewports:[],inputs:[],allStations:[]};
const watch=page=>{
  page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
  page.on('response',r=>{if(r.status()>=400)errors.push(`${r.status()} ${r.url()}`);});
};
const wait=async(page,offset)=>{await page.waitForFunction(v=>window.gongga?.snapshot()?.offset===v,offset);await page.evaluate(()=>new Promise(r=>requestAnimationFrame(r)));};
async function verifyStation(page,offset,{sameScreen=false}={}) {
  const expected=scene.stations.find(s=>s.offset_m===offset);
  const detail=JSON.parse(fs.readFileSync('public/gongga/'+expected.detail_file));
  const surface=Math.max(0,(detail.contours[512][2]-detail.contours[512][1])*60);
  const result=await page.evaluate(()=>{
    const s=gongga.snapshot(),canvas=document.querySelector('#profile'),ctx=canvas.getContext('2d'),p=s.profile.plot;
    const pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
    // Plot coordinates use the canvas context transform, including fractional CSS widths.
    const {a:sx,d:sy}=ctx.getTransform();
    let fillPixels=0,fillOutside=0;
    for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++){
      const i=(y*canvas.width+x)*4;
      if(pixels[i]===158&&pixels[i+1]===174&&pixels[i+2]===160){
        fillPixels++;
        if(x+.5<p.left*sx||x+.5>p.right*sx||y+.5<p.top*sy||y+.5>p.bottom*sy)fillOutside++;
      }
    }
    const ids=['view','detail','east','position','control-distance','surface-margin','margin','profile','profile-caption','angle','angle-caption'];
    return{...s,fillPixels,fillOutside,text:Object.fromEntries(['control-distance','surface-margin','margin','explanation','angle-caption','profile-caption'].map(id=>[id,document.getElementById(id).textContent])),rects:Object.fromEntries(ids.map(id=>[id,document.getElementById(id).getBoundingClientRect().toJSON()])),scrollY,viewport:{width:innerWidth,height:innerHeight}};
  });
  assert.equal(result.offset,offset);assert.equal(await page.locator('#station').inputValue(),String(offset));
  assert.ok(Math.abs(result.margin-expected.foreground_margin_deg)<1e-9);
  assert.ok(Math.abs(result.controlDistance-expected.control_distance_m)<1e-6);
  assert.ok(Math.abs(result.reading.exposedMinutes-surface)<1e-9);
  const distance=expected.control_distance_m<1000?`${expected.control_distance_m.toFixed(0)} m`:`${(expected.control_distance_m/1000).toFixed(2)} km`;
  assert.equal(result.text['control-distance'],distance);
  assert.equal(result.text['surface-margin'],surface>0?`${surface.toFixed(2)}′`:'0′ · 被挡');
  assert.equal(result.text.margin,Math.abs(expected.foreground_margin_deg)<1?`${expected.foreground_margin_deg>=0?'+':'−'}${(Math.abs(expected.foreground_margin_deg)*60).toFixed(2)}′`:`${expected.foreground_margin_deg>=0?'+':'−'}${Math.abs(expected.foreground_margin_deg).toFixed(3)}°`);
  const ratio=result.profile.exaggeration>=1?result.profile.exaggeration:1/result.profile.exaggeration;
  const scaleText=`纵向${result.profile.exaggeration>=1?'夸张':'压缩'} ×${ratio.toFixed(3)}`;
  assert.ok(result.text['profile-caption'].includes(scaleText));
  assert.match(result.text['profile-caption'],/最大仰角前景坡/);
  assert.match(result.text['angle-caption'],/灰带为共同视场 5–9°，中心放大为 6–8°/);
  if(expected.control_distance_m<1000)assert.match(result.text.explanation,/共同视场上沿 9°（中心放大上沿 8°）/);
  assert.ok(result.fillPixels>100);assert.equal(result.fillOutside,0,`profile fill invades axis at ${offset}`);
  for(const [d,z] of detail.profile.filter(p=>p[0]<=result.profile.maxD))assert.ok(z>=result.profile.minZ&&z<=result.profile.maxZ,`${offset}: missing ${d}/${z}`);
  if(surface===0)assert.doesNotMatch(result.text.explanation,/露出 [\d.]+|浅蓝色.*露出/);
  if(sameScreen){assert.equal(result.scrollY,0);for(const [id,r]of Object.entries(result.rects)){assert.ok(r.top>=0&&r.bottom<=result.viewport.height,`${id} outside first screen at ${offset}: ${r.bottom}`);}}
  return result;
}
try {
  server=await preview({preview:{host:'127.0.0.1',port:0,open:false},logLevel:'silent'});
  const url=`http://127.0.0.1:${server.httpServer.address().port}/gongga.html`;
  browser=await chromium.launch({executablePath:chrome,headless:true});
  const context=await browser.newContext({viewport:{width:1366,height:768},deviceScaleFactor:1});
  await context.route('**/*',route=>{if(!route.request().url().startsWith('http://127.0.0.1:')) {external.push(route.request().url());return route.abort();}return route.continue();});
  const page=await context.newPage();page.setDefaultTimeout(10000);watch(page);
  async function snap(name) {await page.screenshot({path:path.join(out,name+'.jpg'),type:'jpeg',quality:85});}
  await page.goto(url);await wait(page,0);await page.evaluate(()=>document.fonts.ready);
  const baseline=await page.locator('#detail').evaluate(c=>c.toDataURL());
  report.stations.push(await verifyStation(page,0,{sameScreen:true}));await snap('A-desktop');
  report.initialRequests=await page.evaluate(()=>performance.getEntriesByType('resource').map(r=>({name:r.name.split('/').at(-1),bytes:r.transferSize})));
  assert.equal(report.initialRequests.filter(r=>r.name.endsWith('.bin')).length,1);
  for(const offset of [-100,175,200,225,300,0]) {
    await page.locator(offset===0?'#reset':`[data-offset="${offset}"]`).click();await wait(page,offset);
    report.stations.push(await verifyStation(page,offset,{sameScreen:true}));
    await snap(offset===0?'A-return':`station-${offset}`);
  }
  assert.equal(await page.locator('#detail').evaluate(c=>c.toDataURL()),baseline);report.inputs.push('pixel-identical reset A');
  // Visit the complete user-reachable state set; check DOM values against offline station files.
  for(const s of scene.stations){await page.locator('#station').fill(String(s.offset_m));await wait(page,s.offset_m);const r=await verifyStation(page,s.offset_m);report.allStations.push({offset:r.offset,profile:r.profile,reading:r.reading,fillOutside:r.fillOutside});}
  await page.locator('#reset').click();await wait(page,0);
  await page.locator('#station').focus();await page.keyboard.press('ArrowRight');await wait(page,25);report.inputs.push('keyboard +25 m');
  await page.keyboard.press('Home');await wait(page,-300);await page.keyboard.press('End');await wait(page,450);report.inputs.push('Home / End');
  const box=await page.locator('#station').boundingBox();
  await page.mouse.move(box.x+box.width-6,box.y+box.height/2);await page.mouse.down();await page.mouse.move(box.x+box.width*.5,box.y+box.height/2,{steps:10});await page.mouse.up();
  await page.waitForFunction(()=>gongga.snapshot().offset<450);report.inputs.push('real pointer drag');
  await page.locator('#station').evaluate(el=>{for(const v of [-100,175,300,0]){el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));}});await wait(page,0);report.inputs.push('rapid station race');
  await page.locator('#hidden').check();assert.equal(await page.evaluate(()=>gongga.snapshot().hidden),true);
  assert.notEqual(await page.locator('#detail').evaluate(c=>c.toDataURL()),baseline);await page.locator('#hidden').uncheck();
  assert.equal(await page.locator('#detail').evaluate(c=>c.toDataURL()),baseline);report.inputs.push('透视 changes pixels, then restores');
  const c=await page.evaluate(()=>gongga.snapshot().centre),detailBox=await page.locator('#detail').boundingBox();
  await page.locator('#detail').click({position:{x:detailBox.width/2,y:(8-(c[1]+c[2])/2)/2*detailBox.height}});
  assert.match(await page.locator('#picked').textContent(),/目标圆内 DSM，距你 4[5-9]\.\d+ km/);report.inputs.push('measure exposed distant surface');
  await page.locator('[data-offset="200"]').click();await wait(page,200);await page.locator('#detail').click({position:{x:detailBox.width/2,y:detailBox.height/2}});
  assert.match(await page.locator('#picked').textContent(),/距你 \d+ m/);
  assert.match(await page.locator('#picked').textContent(),/第一表面（采样）/);
  assert.match(await page.locator('#picked').textContent(),/最大仰角前景坡，距离可不同/);
  const measured=await page.evaluate(()=>({first:gongga.sample(0,7).distance,control:gongga.snapshot().controlDistance,text:document.querySelector('#picked').textContent}));
  assert.ok(Math.abs(measured.first-measured.control)>1,'first surface and maximum-angle control are distinct positions');
  report.measurement=measured;report.inputs.push('measure near foreground');
  await page.locator('#reset').click();await wait(page,0);
  const curveBox=await page.locator('#curve').boundingBox();
  await page.locator('#curve').click({position:{x:47+(175+300)/750*(curveBox.width-63),y:60}});await wait(page,175);report.inputs.push('curve selects +175');
  await page.evaluate(()=>scrollTo(0,0));
  await page.locator('#east').click();await wait(page,200);await page.locator('#west').click();await wait(page,175);report.inputs.push('+175 → +200 → +175 buttons');
  for(const width of [1920,1366,1360,1440,768,390,844,320,1366]) {
    await page.setViewportSize({width,height:width===1920?1080:width===844?390:width>=1000?768:844});await page.waitForTimeout(100);
    const dimensions=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,canvases:[...document.querySelectorAll('canvas')].map(c=>({id:c.id,w:c.clientWidth,h:c.clientHeight}))}));
    assert.ok(dimensions.scroll<=width,JSON.stringify(dimensions));
    if(width>=1000)await verifyStation(page,175,{sameScreen:true});
    report.viewports.push(dimensions);await snap('width-'+width);
  }
  const phone=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true,deviceScaleFactor:1});
  await phone.route('**/*',route=>{if(!route.request().url().startsWith('http://127.0.0.1:')){external.push(route.request().url());return route.abort();}return route.continue();});
  const touch=await phone.newPage();touch.setDefaultTimeout(10000);watch(touch);await touch.goto(url);await wait(touch,0);
  const phoneRects=await touch.evaluate(()=>Object.fromEntries(['view','east','margin','control-distance'].map(id=>[id,document.getElementById(id).getBoundingClientRect().toJSON()])));
  for(const [id,r]of Object.entries(phoneRects))assert.ok(r.top>=0&&r.bottom<=844,`${id}: phone same screen`);report.phoneFirstScreen=phoneRects;
  for(const offset of [175,200,225,300,-100,0]){
    await touch.locator(offset===0?'#reset':`[data-offset="${offset}"]`).tap();await wait(touch,offset);await verifyStation(touch,offset);
    assert.equal(await touch.evaluate(()=>scrollY),0,'touch station must retain scene and controls');
    await touch.screenshot({path:path.join(out,`touch-${offset}.jpg`),type:'jpeg',quality:85});
  }report.inputs.push('touch all six key stations, no scroll');
  await touch.locator('[data-offset="200"]').tap();await wait(touch,200);
  await touch.locator('#detail-tab').tap();assert.equal(await touch.locator('#detail').isVisible(),true);assert.equal(await touch.locator('#view').isVisible(),false);
  await touch.locator('#detail').tap({position:{x:120,y:120}});assert.match(await touch.locator('#picked').textContent(),/距你|天空/);
  assert.match(await touch.locator('#explanation').textContent(),/共同视场上沿 9°（中心放大上沿 8°）/);
  assert.match(await touch.locator('#angle-caption').textContent(),/灰带为共同视场 5–9°，中心放大为 6–8°/);
  for(const viewport of [{width:844,height:390},{width:390,height:844}]){
    await touch.setViewportSize(viewport);await touch.waitForTimeout(100);
    assert.equal(await touch.evaluate(()=>gongga.snapshot().offset),200);assert.equal(await touch.locator('#detail').isVisible(),true);
    assert.equal(await touch.locator('#detail-tab').getAttribute('aria-pressed'),'true');await verifyStation(touch,200);
  }
  await touch.screenshot({path:path.join(out,'touch-detail.jpg'),type:'jpeg',quality:85});
  await touch.locator('#overview-tab').tap();assert.equal(await touch.locator('#view').isVisible(),true);report.inputs.push('touch two view levels and measure');
  await touch.locator('[data-offset="175"]').tap();await wait(touch,175);await touch.locator('#east').tap();await wait(touch,200);report.inputs.push('touch east: 26.62 km → 25 m');
  const slider=await touch.locator('#station').boundingBox(),cdp=await phone.newCDPSession(touch);
  const tx=slider.x+slider.width*.4,ty=slider.y+slider.height/2;
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:tx,y:ty}]});
  for(let i=1;i<=5;i++)await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:tx+slider.width*.35*i/5,y:ty}]});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await touch.waitForFunction(()=>gongga.snapshot().offset!==200);report.inputs.push('touch slider drag');
  await phone.close();
  await page.locator('a[href="#method-title"]').click();assert.ok(await page.locator('#method-title').isVisible());
  await page.locator('.site-brand').click();await page.waitForURL(new URL('/',url).href);assert.ok(await page.locator('main').isVisible());
  await page.goto(url);await wait(page,0);report.inputs.push('method, return and direct entry');
  dev=await createServer({server:{host:'127.0.0.1',port:0,open:false},logLevel:'silent'});await dev.listen();
  const devURL=`http://127.0.0.1:${dev.httpServer.address().port}/gongga.html`;
  await page.goto(devURL);await wait(page,0);assert.deepEqual(await page.evaluate(()=>gongga.snapshot().errors),[]);
  assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  Object.assign(report,{productionURL:url,devURL,errors,externalRequests:external,browser:await browser.version(),passed:true});
  fs.writeFileSync(path.join(out,'browser.json'),JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({passed:true,out,allStations:report.allStations.length,inputs:report.inputs,viewports:report.viewports.map(v=>v.width)},null,2));
} finally {await browser?.close();await dev?.close();await new Promise(r=>server?.httpServer.close(r)||r());}
