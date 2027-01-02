// Actual Chromium/WebGL, no screenshot stand-ins. --dev also supported.
import { chromium } from 'playwright-core';
import { createServer } from 'vite';
import { preview } from './static-server.mjs';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const flag=process.argv.indexOf('--out');
const out=flag<0?fs.mkdtempSync(path.join(os.tmpdir(),'meili-wall-')):path.resolve(process.argv[flag+1]);
fs.mkdirSync(out,{recursive:true});
const dev=process.argv.includes('--dev'),errors=[],records=[];
const chrome=process.env.CHROME||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].find(fs.existsSync);
let server,browser,passed=false;
try{
 server=dev?await createServer({server:{host:'127.0.0.1',port:0},logLevel:'silent'}):await preview({preview:{host:'127.0.0.1',port:0},logLevel:'silent'});
 if(dev)await server.listen();
 const url=`http://127.0.0.1:${server.httpServer.address().port}`;
 browser=await chromium.launch({executablePath:chrome,headless:true,args:['--enable-unsafe-swiftshader']});
 const page=await browser.newPage({viewport:{width:1366,height:768},deviceScaleFactor:1});
 page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 await page.route('**/*',r=>new URL(r.request().url()).origin===url?r.continue():r.abort());
 const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
 const shot=async name=>page.screenshot({path:path.join(out,name+'.jpg'),type:'jpeg',quality:85,fullPage:process.argv.includes('--full-page')});
 await page.goto(url);await page.waitForFunction(()=>!!window.experiment);
 await page.evaluate(()=>{
  window.rgb=()=>{const gl=experiment.renderer.getContext(),p=new Uint8Array(gl.drawingBufferWidth*gl.drawingBufferHeight*4);gl.readPixels(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight,gl.RGBA,gl.UNSIGNED_BYTE,p);return p;};
  window.eq=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 });
 await page.locator('#mode-wall').click();await settle();
 const desktop=await page.evaluate(()=>({scene:document.querySelector('.scene').getBoundingClientRect().bottom,profile:document.querySelector('#profile').getBoundingClientRect().bottom,controls:document.querySelector('#wall-level').getBoundingClientRect().bottom}));
 assert.ok(desktop.scene<768&&desktop.profile<768&&desktop.controls<768,JSON.stringify(desktop));records.push({desktop});
 assert.match(await page.title(),/山脊两翼/);
 const frame=await page.evaluate(()=>({camera:experiment.camera.projectionMatrix.toArray(),position:experiment.camera.position.toArray(),quaternion:experiment.camera.quaternion.toArray(),section:experiment.snapshot().section,viewport:[experiment.renderer.domElement.width,experiment.renderer.domElement.height]}));
 assert.ok(Math.abs(frame.viewport[0]/frame.viewport[1]-2)<.005);
 await page.locator('#enlarge').click();await settle();
 assert.deepEqual(await page.evaluate(()=>experiment.camera.projectionMatrix.toArray()),frame.camera);
 await page.keyboard.press('Escape');await settle();
 assert.deepEqual(await page.evaluate(()=>experiment.camera.projectionMatrix.toArray()),frame.camera);


 // Expanded detail must never push a physically bottom-aligned hold button.
 for(const width of [320,390]) {
  await page.setViewportSize({width,height:568});
  await page.locator('#wall-details').evaluate(el=>{el.open=true;});
  for(const name of ['narrow','wall']) {
   await page.locator(`[data-wall-case="${name}"]`).click();
   for(const index of width===320?[5,0,1,2,3,4,6,7]:[5]) {
    await page.locator('#wall-level').evaluate((el,i)=>{el.value=i;el.dispatchEvent(new Event('input'));},index);await settle();
    const hold=page.locator('#hold-original');await hold.scrollIntoViewIfNeeded();
    await page.evaluate(()=>{const r=document.querySelector('#hold-original').getBoundingClientRect();scrollBy(0,r.bottom-innerHeight+1);window.beforeHoldRGB=rgb();});
    const capture=()=>page.evaluate(()=>{const r=document.querySelector('#hold-original').getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,scrollY,noteHeight:document.querySelector('#wall-zoom-note').getBoundingClientRect().height};});
    const before=await capture();assert.ok(Math.abs(before.y+before.height-567)<2);
    await page.mouse.move(before.x+before.width/2,before.y+before.height/2);await page.mouse.down();await settle();
    const during=await capture();assert.equal(await hold.getAttribute('aria-pressed'),'true');assert.equal(await page.evaluate(()=>experiment.wall.name),'real');
    await page.screenshot({path:path.join(out,`bottom-expanded-${width}-${name}-${index}.jpg`),type:'jpeg',quality:85});
    await page.mouse.up();await settle();const after=await capture();
    const record={expandedBottomHold:{width,name,index,before,during,after}};records.push(record);
    // Persist before assertions so a known-bad build leaves a useful trace.
    fs.writeFileSync(path.join(out,'expanded-bottom-hold.json'),JSON.stringify(records.filter(r=>r.expandedBottomHold),null,2)+'\n');
    for(const observed of [during,after]) for(const key of ['x','y','width','height','scrollY'])
     assert.ok(Math.abs(before[key]-observed[key])<.1,JSON.stringify(record));
    assert.equal(await hold.getAttribute('aria-pressed'),'false');assert.equal(await page.evaluate(()=>experiment.wall.name),name);
    assert.equal(await page.evaluate(()=>eq(beforeHoldRGB,rgb())),true);
   }
  }
 }
 await page.locator('#wall-details').evaluate(el=>{el.open=false;});
 await page.setViewportSize({width:1366,height:768});await page.evaluate(()=>scrollTo(0,0));await settle();
 for(const name of ['real','narrow','wall']){
  await page.locator(`[data-wall-case="${name}"]`).click();await settle();
  assert.deepEqual(await page.evaluate(()=>experiment.camera.projectionMatrix.toArray()),frame.camera);
  assert.deepEqual(await page.evaluate(()=>experiment.snapshot().section),frame.section);
  await page.evaluate(()=>{window.still=rgb();});
  for(let i=0;i<8;i++){
   await page.locator('#wall-level').evaluate((el,i)=>{el.value=i;el.dispatchEvent(new Event('input'));},i);await settle();
   assert.equal(await page.evaluate(()=>eq(still,rgb())),true,'q must not alter any mountain pixel');
   records.push(await page.evaluate(()=>experiment.wall));
  }
  await page.locator('[data-wall-q="0.8"]').click();await settle();await shot(name+'-800');
  await page.locator('[data-wall-q="0.95"]').click();await settle();await shot(name+'-950');
 }
 await page.locator('#wall-before').click();await settle();await shot('wall-869');
 await page.locator('#wall-level').focus();await page.keyboard.press('ArrowRight');await settle();
 assert.equal(await page.evaluate(()=>experiment.wall.q),.870);
 assert.ok(Math.abs(await page.evaluate(()=>experiment.wall.connectedDegrees)-25.250090)<1e-6);

 const projected=await page.evaluate(()=>{
  const viewport=document.querySelector('#viewport'),circle=document.querySelector('#wall-overlay circle');
  const theta=2.4791390357805017*Math.PI/180,alpha=8.283775480016656*Math.PI/180,pitch=2*Math.PI/180;
  const d=Math.cos(theta),y=Math.tan(alpha),depth=d*Math.cos(pitch)+y*Math.sin(pitch),scale=Math.tan(19*Math.PI/180);
  const expected=[(1+Math.sin(theta)/depth/scale/2)*viewport.clientWidth/2,(1-(y*Math.cos(pitch)-d*Math.sin(pitch))/depth/scale)*viewport.clientHeight/2];
  return {expected,actual:[Number(circle.getAttribute('cx')),Number(circle.getAttribute('cy'))]};
 });
 assert.ok(projected.actual.every((v,i)=>Math.abs(v-projected.expected[i])<1e-7));records.push({saddleProjection:projected});
 async function checkZoom(name,q) {
  const record=await page.evaluate(()=>{
   const svg=document.querySelector('#wall-zoom');
   const roots=[...svg.querySelectorAll('[data-zoom-crossing]')].map(e=>({theta:Number(e.dataset.zoomCrossing),x:Number(e.getAttribute('cx')),y:Number(e.getAttribute('cy'))}));
   const segments=[...svg.querySelectorAll('[data-zoom-segment]')].map(e=>({type:e.dataset.zoomSegment,stroke:e.getAttribute('stroke'),d:e.getAttribute('d')}));
   return {roots,segments,note:document.querySelector('#wall-zoom-note').textContent};
  });
  assert.equal(record.roots.length,2,`${name} ${q}: two roots rendered`);
  assert.ok(record.roots.every(p=>p.x>54&&p.x<281&&p.y>26&&p.y<125));
  for(const [type,colour] of [['central','#167963'],['other','#dba042']]) {
   const segment=record.segments.find(p=>p.type===type);assert.ok(segment,`${name} ${q}: ${type} visible`);assert.equal(segment.stroke,colour);
   const [x,y,end]=segment.d.match(/-?\d+(?:\.\d+)?/g).map(Number);
   assert.ok(end-x>8&&x>=52&&end<=284&&y>26&&y<125);
  }
  const width=record.roots[1].theta-record.roots[0].theta;
  assert.ok(record.note.includes(`当前断口 ${width.toFixed(6)}°`));
  records.push({zoom:{name,q,...record}});
  await page.locator('#wall-zoom').screenshot({path:path.join(out,`${name}-${String(q).slice(2)}-zoom.jpg`),type:'jpeg',quality:90});
 }
 await page.locator('#wall-details summary').click();await checkZoom('wall',.870);await shot('wall-870-detail');
 await page.locator('#wall-after').click();await settle();await checkZoom('wall',.871);await shot('wall-871-detail');
 await page.evaluate(()=>window.changed=rgb());
 const hold=page.locator('#hold-original');await hold.focus();await page.keyboard.down('Space');await settle();
 assert.equal(await page.evaluate(()=>experiment.wall.name),'real');
 assert.equal(await page.evaluate(()=>eq(changed,rgb())),false);
 await shot('wall-held');await page.keyboard.up('Space');await settle();
 assert.equal(await page.evaluate(()=>eq(changed,rgb())),true);
 await page.locator('#wall-lines').uncheck();await settle();
 assert.equal(await page.locator('#wall-overlay').isVisible(),false);
 assert.equal(await page.evaluate(()=>eq(changed,rgb())),true);await shot('wall-clean');
 await page.locator('#wall-lines').check();
 await page.locator('[data-wall-case="real"]').click();await page.locator('#wall-before').click();await shot('real-760-detail');
 await page.locator('#wall-level').evaluate(el=>{el.value=1;el.dispatchEvent(new Event('input'));});await settle();await checkZoom('real',.761);
 await page.locator('#wall-after').click();await settle();await checkZoom('real',.762);await shot('real-762-detail');
 await page.locator('#wall-details summary').click();
 for(const width of [320,390]){
  await page.setViewportSize({width,height:568});await page.evaluate(()=>scrollTo(0,0));await settle();
  for(const name of ['wall','narrow','real']){
   await page.locator(`[data-wall-case="${name}"]`).click();await settle();
   const r=await page.locator('.scene').boundingBox();assert.ok(r.y>=0&&r.y+r.height<568);
  }
  await page.evaluate(()=>scrollTo(0,0));await shot('mobile-'+width);
  await page.locator('#wall-level').scrollIntoViewIfNeeded();
  const range=await page.locator('#wall-level').boundingBox();
  await page.mouse.move(range.x+range.width*.15,range.y+range.height/2);await page.mouse.down();await page.mouse.move(range.x+range.width*.75,range.y+range.height/2,{steps:5});await page.mouse.up();await settle();
  const visible=await page.evaluate(()=>{const a=document.querySelector('.scene').getBoundingClientRect(),b=document.querySelector('#wall-readout').getBoundingClientRect();return {scene:[a.top,a.bottom],readout:[b.top,b.bottom],overflow:document.documentElement.scrollWidth>innerWidth};});
  assert.ok(visible.scene[0]>=0&&visible.scene[1]<568&&visible.readout[1]<=568,JSON.stringify(visible));assert.equal(visible.overflow,false);
  records.push({width,drag:visible});await shot('mobile-drag-'+width);
 }
 await page.locator('[data-wall-case="wall"]').click();await page.locator('#wall-before').click();await settle();
 await hold.scrollIntoViewIfNeeded();const wallHold=await hold.boundingBox();
 await page.mouse.move(wallHold.x+wallHold.width/2,wallHold.y+wallHold.height/2);await page.mouse.down();await settle();
 assert.equal(await page.evaluate(()=>experiment.wall.name),'real');await shot('mobile-wall-held');await page.mouse.up();await settle();
 assert.equal(await page.evaluate(()=>experiment.wall.name),'wall');
 // Regression: long original/local state labels at the physical bottom of 320×568.
 await page.setViewportSize({width:320,height:568});await page.locator('#mode-local').click();await page.selectOption('#local-case','visible_718');await settle();
 await hold.scrollIntoViewIfNeeded();await page.evaluate(()=>{const r=document.querySelector('#hold-original').getBoundingClientRect();scrollBy(0,r.bottom-innerHeight+1);});
 const before=await hold.boundingBox();assert.ok(Math.abs(before.y+before.height-567)<2);
 await page.mouse.move(before.x+before.width/2,before.y+before.height/2);await page.mouse.down();await settle();
 const during=await hold.boundingBox();assert.ok(Math.abs(before.y-during.y)<.1,'hold must not move button');
 assert.equal(await hold.getAttribute('aria-pressed'),'true');await shot('320-bottom-held');await page.mouse.up();await settle();
 assert.equal(await hold.getAttribute('aria-pressed'),'false');records.push({bottomHold:{before,during}});
 await page.locator('#reset').click();assert.equal(await page.evaluate(()=>experiment.mode),'overall');assert.equal(await page.evaluate(()=>experiment.amount),0);
 await page.locator('#mode-wall').click();await settle();assert.equal(await page.evaluate(()=>experiment.wall.name),'real');assert.equal(await page.evaluate(()=>experiment.wall.q),.8);
 assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify({status:'passed',dev,records,errors,checks:['24 q: identical WebGL pixels per case','three fixed cameras and full centre sections','wall .870 disconnected','keyboard and pointer q input','hold pixel restoration and real readout','hide lines leaves pixels fixed','320/390 mountain and readout visible while dragging','320x568 bottom hold button position stable','reset overall']},null,2)+'\n');
 passed=true;
 console.log('PASS wall browser',dev?'dev':'production',out);
}finally{
 // Vite/Chromium shutdown can stall after all checks. Bound cleanup; on forced
 // exit the owned child pipes close too. Never turn a failed assertion green.
 let timer;
 const closed=await Promise.race([
  (async()=>{await browser?.close();await server?.close();return true;})(),
  new Promise(resolve=>{timer=setTimeout(()=>resolve(false),10000);}),
 ]);
 clearTimeout(timer);
 if(!closed){
  server?.httpServer?.closeAllConnections();
  server?.httpServer?.close();
  console.error('Bounded verifier shutdown: terminating owned process after cleanup timeout');
  process.exit(passed?0:1);
 }
}
