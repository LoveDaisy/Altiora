// Production Chrome verification; outputs belong outside the delivery worktree.
import {chromium} from 'playwright-core';
import { preview } from '../static-server.mjs';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const flag=process.argv.indexOf('--out'),out=flag<0?fs.mkdtempSync(path.join(os.tmpdir(),'namcha-parallax-')):path.resolve(process.argv[flag+1]);
fs.mkdirSync(out,{recursive:true});
const trackBytes=fs.readFileSync(new URL('../../public/namcha-track/track.json',import.meta.url)),track=JSON.parse(trackBytes);
const chrome=process.env.CHROME||['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].find(fs.existsSync);
assert.ok(chrome,'Set CHROME to production Chrome/Chromium');
const nf=(n,d=2)=>Number(n).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const errors=[],external=[],requests=[],frames=[],layouts=[],rayLayouts=[],markerComparisons=[],directionNegativeControls=[],metadataChecks=[],checks=[],imageHashes=new Map();let browser,server;
const close=(a,b,t=1e-7)=>assert.ok(Math.abs(a-b)<t,`${a} != ${b}`);
const settle=p=>p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
const state=p=>p.evaluate(()=>namchaParallax.snapshot());
const wait=(p,id)=>p.waitForFunction(id=>window.namchaParallax?.snapshot().displayed?.id===id&&!window.namchaParallax.snapshot().pending,id);
async function choose(p,id){await p.evaluate(id=>namchaParallax.choose(id),id);await wait(p,id);await settle(p);}
async function unpublished(p){
 const snap=await state(p);assert.equal(snap.ready,false);assert.equal(snap.displayed,null);assert.equal(snap.requested,null);assert.deepEqual(snap.cache,[]);
 assert.equal(await p.locator('[data-station],#track-ticks i,#track-overlay [data-point]').count(),0);
 for(const selector of ['#track-legend','#track-depth-readings','#track-geometry'])assert.equal(await p.locator(selector).textContent(),'');
 assert.equal(await p.locator('#track-distance-label').textContent(),'—');
 for(const selector of ['#track-distance','#track-prev','#track-next','#track-hold','#track-raised','#track-resume'])assert.equal(await p.locator(selector).isDisabled(),true);
}
function angle(s,t){
 // Independent observer-centered Cartesian sphere, no frontend projection helpers.
 const rad=Math.PI/180,R=6371008.8,lo=s.lon*rad,la=s.lat*rad,L=t.lon*rad,P=t.lat*rad;
 const v=[(R+t.height_m)*Math.cos(P)*Math.cos(L)-(R+s.eye_absolute_m)*Math.cos(la)*Math.cos(lo),(R+t.height_m)*Math.cos(P)*Math.sin(L)-(R+s.eye_absolute_m)*Math.cos(la)*Math.sin(lo),(R+t.height_m)*Math.sin(P)-(R+s.eye_absolute_m)*Math.sin(la)];
 const east=-Math.sin(lo)*v[0]+Math.cos(lo)*v[1],north=-Math.sin(la)*Math.cos(lo)*v[0]-Math.sin(la)*Math.sin(lo)*v[1]+Math.cos(la)*v[2],up=Math.cos(la)*Math.cos(lo)*v[0]+Math.cos(la)*Math.sin(lo)*v[1]+Math.sin(la)*v[2];
 const bearing=(Math.atan2(east,north)/rad+360)%360,relative=((bearing-s.azimuth_deg+540)%360)-180;
 return{relative,elevation:Math.atan2(up,Math.hypot(east,north))/rad};
}
const canvasHash=async p=>createHash('sha256').update(await p.locator('#track-mountain').evaluate(c=>c.toDataURL())).digest('hex');
async function evidence(p,s){
 const snap=await state(p);assert.equal(snap.displayed.id,s.id);assert.deepEqual(snap.displayed,s);
 const view=await p.evaluate(()=>{const stage=document.querySelector('#track-stage'),b=stage.getBoundingClientRect(),svg=document.querySelector('#track-overlay');return{w:b.width,h:b.height,title:document.querySelector('#track-frame').textContent,readings:document.querySelector('#track-depth-readings').textContent,legend:document.querySelector('#track-legend').textContent,geometry:document.querySelector('#track-geometry').textContent,markers:['near','far'].map(k=>{const el=svg.querySelector(`[data-point="${k}"]`),b=el.getBBox();return{x:b.x+b.width/2,y:b.y+b.height/2,tag:el.tagName};}),scale:svg.querySelector('.track-scale path').getBBox().width,overflow:document.documentElement.scrollWidth>innerWidth};});
 const key=`${s.id}/${view.w}/${view.h}`,hash=await canvasHash(p);if(imageHashes.has(key))assert.equal(hash,imageHashes.get(key),'return to same complete frame restores pixels');imageHashes.set(key,hash);view.canvas_sha256=hash;
 assert.equal(view.overflow,false);
 for(const [i,key] of ['near_front_A10','far_front_B10'].entries()){
  const a=angle(s,track.targets[key]),point=s.points[key];close(a.relative,point.relative_deg,1e-6);close(a.elevation,point.elevation_deg,1e-6);
  close(view.markers[i].x,(a.relative+30)/60*view.w,.001);close(view.markers[i].y,view.h/2-(a.elevation-15)*view.w/60,.001);
  assert.ok(view.markers[i].x>=9&&view.markers[i].x<=view.w-9&&view.markers[i].y>=9&&view.markers[i].y<=view.h-9,JSON.stringify({s:s.id,view}));
 }
 close(view.scale,view.w*5/60,.001);assert.equal(view.markers[1].tag,s.points.far_front_B10.los.visible?'circle':'path');
 assert.ok(view.geometry.includes(nf(s.eye_absolute_m)));assert.ok(view.geometry.includes(nf(s.points.near_front_A10.relative_deg)));assert.ok(view.geometry.includes(nf(s.points.far_front_B10.elevation_deg)));assert.ok(view.geometry.includes(nf(s.target_angle_deg,3)));assert.match(view.legend,/同一近坡点/);assert.doesNotMatch(view.legend,/\d/);assert.ok(view.geometry.includes(nf(s.lon,8))&&view.geometry.includes(nf(s.lat,8)));
 for(const k of ['9','10']){const d=s.first_hits[k]?.distance_m;assert.ok(view.readings.includes(d<1000?nf(d,1):nf(d/1000,2)));}
 assert.ok(view.readings.includes(nf(s.relative10.angle_deg,4)));frames.push({id:s.id,distance_from_A_m:s.distance_from_A_m,farVisible:s.points.far_front_B10.los.visible,...view});
}
async function rayEvidence(p,s,viewport){
 const v=await p.evaluate(()=>{
  const svg=document.querySelector('#track-overlay'),stage=document.querySelector('#track-stage').getBoundingClientRect();
  const box=el=>{const b=el.getBoundingClientRect();return{x:b.x-stage.x,y:b.y-stage.y,w:b.width,h:b.height};};
  return{w:stage.width,h:stage.height,viewBox:svg.getAttribute('viewBox'),labels:[...svg.querySelectorAll('[data-ray-label]')].map(g=>({a:Number(g.dataset.rayLabel),text:g.textContent,box:box(g.querySelector('text')),badge:box(g.querySelector('rect')),font:parseFloat(getComputedStyle(g.querySelector('text')).fontSize)})),anchors:[...svg.querySelectorAll('[data-ray]')].map(g=>({a:Number(g.dataset.ray),x:Number(g.dataset.anchorX),y:Number(g.dataset.anchorY),end:g.querySelector('path').getAttribute('d'),paths:[...g.querySelectorAll('path')].map(el=>({d:el.getAttribute('d'),stroke:getComputedStyle(el).stroke,width:parseFloat(getComputedStyle(el).strokeWidth)}))})),markers:[...svg.querySelectorAll('[data-point]')].map(el=>({id:el.dataset.point,box:box(el)})),mask:!!svg.querySelector('mask'),column:svg.querySelector('.track-column-label')?.textContent};
 });
 const intersects=(a,b,gap=0)=>a.x<b.x+b.w+gap&&a.x+a.w+gap>b.x&&a.y<b.y+b.h+gap&&a.y+a.h+gap>b.y;
 assert.deepEqual(v.labels.map(v=>v.a).sort((a,b)=>a-b),[9,10],'ray label directions must be exactly [9,10]');
 assert.deepEqual(v.anchors.map(v=>v.a).sort((a,b)=>a-b),[9,10],'ray anchor directions must be exactly [9,10]');
 assert.equal(v.column,'右10°');assert.ok(v.mask);
 assert.equal(intersects(v.labels[0].badge,v.labels[1].badge,4),false,'ray readout badges need 4px separation');
 for(const label of v.labels){
  assert.ok(label.font>=12);assert.ok(label.box.w>50&&label.box.h>=12);
  assert.ok(label.badge.x>=4&&label.badge.y>=4&&label.badge.x+label.badge.w<=v.w-4&&label.badge.y+label.badge.h<=v.h-4,JSON.stringify(v));
  assert.equal(label.text,`${label.a}° · ${s.first_hits[label.a].distance_m<1000?nf(s.first_hits[label.a].distance_m,1)+' m':nf(s.first_hits[label.a].distance_m/1000,2)+' km'}`);
  for(const mark of v.markers)assert.equal(intersects(label.badge,mark.box,3),false,JSON.stringify({station:s.id,viewport,label,mark}));
 }
 for(const anchor of v.anchors){
  assert.equal(anchor.paths.length,2);assert.equal(anchor.paths[0].d,anchor.paths[1].d);
  assert.ok(anchor.paths[0].width>anchor.paths[1].width);assert.notEqual(anchor.paths[0].stroke,anchor.paths[1].stroke);
  // Reconstruct both ray first hits from geographic coordinates, separate from angleY.
  const independent=angle(s,s.first_hits[anchor.a]);close(independent.relative,10,1e-5);close(independent.elevation,anchor.a,1e-5);
  close(anchor.x,(independent.relative+30)/60*v.w,.001);close(anchor.y,v.h/2-(independent.elevation-15)*v.w/60,.001);
  assert.ok(anchor.end.endsWith(`L${anchor.x-20},${anchor.y}H${anchor.x}`));
 }
 rayLayouts.push({station:s.id,viewport,...v});
}

try{
 server=await preview({preview:{host:'127.0.0.1',port:0},logLevel:'silent'});const origin=`http://127.0.0.1:${server.httpServer.address().port}`;
 browser=await chromium.launch({executablePath:chrome,headless:true,args:['--enable-unsafe-swiftshader']});
 async function make(viewport={width:1366,height:900}){const c=await browser.newContext({viewport,hasTouch:true,deviceScaleFactor:1});await c.route('**/*',r=>{const u=r.request().url();if(new URL(u).origin!==origin){external.push(u);return r.abort();}requests.push(new URL(u).pathname);return r.continue();});const p=await c.newPage();p.setDefaultTimeout(12000);p.on('pageerror',e=>errors.push(e.message));return{c,p};}
 const {c,p}=await make();await p.goto(origin+'/namcha.html');await wait(p,'s00');await settle(p);
 assert.deepEqual(requests.filter(u=>u.endsWith('.bin.gz')),['/namcha/max_line.bin.gz'],'default only loads A; no legacy or track preload');
 for(const s of track.stations){await choose(p,s.id);await evidence(p,s);if(['s00','s05','s06','s12'].includes(s.id)){await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(out,`desktop-${s.id}.jpg`),type:'jpeg',quality:85});}}

 // Narrow-screen regression: a true 1° gap is only 4.8px at 320px. Test actual glyph
 // boxes and independent geographic first-hit projections, not nominal font size.
 await p.locator('#track-depth summary').click();
 await p.setViewportSize({width:320,height:680});await choose(p,'s06');
 await p.locator('#track-rays').check();await settle(p);
 let feedback=await p.locator('#track-stage').boundingBox();assert.ok(feedback.y>=0&&feedback.y+feedback.height<=680,'below-fold opt-in returns visible mountain');
 assert.equal(await p.evaluate(()=>document.activeElement.id),'track-ray-button');
 for(const viewport of [{width:320,height:680},{width:390,height:680},{width:667,height:375},{width:1366,height:768}]){
  await p.setViewportSize(viewport);await settle(p);
  for(const id of ['s00','s05','s06','s12']){
   const s=track.stations.find(s=>s.id===id);await choose(p,id);await rayEvidence(p,s,viewport);await evidence(p,s);
   const hash=await canvasHash(p);
   await p.evaluate(()=>scrollTo(0,0));await settle(p);
   const markerClips=await p.locator('#track-overlay [data-point]').evaluateAll(els=>els.map(el=>{const b=el.getBoundingClientRect();return{x:Math.floor(b.x+b.width/2)-5,y:Math.floor(b.y+b.height/2)-5,width:10,height:10};}));
   const marked=[];for(const clip of markerClips)marked.push(await p.screenshot({clip}));
   await p.locator('#track-ray-button').click();assert.equal(await p.locator('[data-ray-label]').count(),0);assert.equal(await canvasHash(p),hash);
   await p.evaluate(()=>scrollTo(0,0));await settle(p);
   const unmarkedClips=await p.locator('#track-overlay [data-point]').evaluateAll(els=>els.map(el=>{const b=el.getBoundingClientRect();return{x:Math.floor(b.x+b.width/2)-5,y:Math.floor(b.y+b.height/2)-5,width:10,height:10};}));
   for(const [i,clip]of unmarkedClips.entries()){
    const off=await p.screenshot({clip});
    const delta=await p.evaluate(async([on,off])=>{const decode=async b=>{const bitmap=await createImageBitmap(new Blob([Uint8Array.from(atob(b),v=>v.charCodeAt(0))],{type:'image/png'})),c=new OffscreenCanvas(10,10),ctx=c.getContext('2d');ctx.drawImage(bitmap,0,0);bitmap.close();return ctx.getImageData(0,0,10,10).data;};const a=await decode(on),b=await decode(off);const diffs=a.map((v,i)=>Math.abs(v-b[i]));return{maxChannelDelta:Math.max(...diffs),centerChannelDelta:Math.max(...diffs.filter((_,i)=>{const x=Math.floor(i/4)%10,y=Math.floor(i/40);return x>=3&&x<7&&y>=3&&y<7;}))};},[marked[i].toString('base64'),off.toString('base64')]);
    // Hollow proxy outline antialiasing varies with SVG paint/compositing state.
    // Its clear interior must remain pixel-identical; retain outer-ring diagnostics.
    // Filled geographic mark centers have a 2/255 antialias allowance.
    markerComparisons.push({id,viewport,marker:i,...delta});
    assert.ok(i===2?delta.centerChannelDelta===0:delta.maxChannelDelta<=2,JSON.stringify({message:'ray pixels must not cover geographic marker centers',id,viewport,i,delta}));
   }
   await p.locator('#track-ray-button').focus();await p.keyboard.press('Enter');assert.equal((await state(p)).rays,true);assert.equal(await canvasHash(p),hash);
   await p.locator('#track-stage').scrollIntoViewIfNeeded();
   if(id==='s06'||(viewport.width===320&&id==='s12'))await p.screenshot({path:path.join(out,`rays-${viewport.width}x${viewport.height}-${id}.jpg`),type:'jpeg',quality:88});
  }
 }
 // Resize without any station reselection so stale SVG viewBox cannot pass.
 for(const viewport of [{width:320,height:680},{width:844,height:390},{width:390,height:680},{width:1920,height:1080}]){
  await p.setViewportSize(viewport);await settle(p);await rayEvidence(p,track.stations[12],viewport);
 }
 await p.setViewportSize({width:320,height:680});await choose(p,'s06');
 // Prove the same rayEvidence assertions reject either missing or repeated
 // direction, separately for labels and geographic anchors in the real DOM.
 for(const attribute of ['data-ray-label','data-ray'])for(const a of [9,10])for(const mutation of ['remove','duplicate','replace-other']){
  const saved=await p.locator('#track-overlay').innerHTML();
  try{
   await p.evaluate(({attribute,a,mutation})=>{const el=document.querySelector(`[${attribute}="${a}"]`);if(mutation==='remove')el.remove();else if(mutation==='duplicate')el.after(el.cloneNode(true));else document.querySelector(`[${attribute}="${a===9?10:9}"]`).replaceWith(el.cloneNode(true));},{attribute,a,mutation});
   const message=attribute==='data-ray'?'ray anchor directions':'ray label directions';
   await assert.rejects(rayEvidence(p,track.stations[6],{width:320,height:680}),e=>e.code==='ERR_ASSERTION'&&e.message.includes(message));
   directionNegativeControls.push({attribute,angle:a,mutation,rejected:true});
  }finally{await p.locator('#track-overlay').evaluate((el,saved)=>el.innerHTML=saved,saved);}
 }
 // Recreate the old 9°/10° labels in Chrome, proving the bbox check catches it.
 const before=await p.evaluate(()=>{const svg=document.querySelector('#track-overlay'),w=svg.clientWidth,h=svg.clientHeight;const nodes=[9,10].map(a=>{const el=document.createElementNS('http://www.w3.org/2000/svg','text');el.textContent=`${a}°`;el.setAttribute('x',w*2/3-42);el.setAttribute('y',h/2-(a-15)*w/60+4);svg.append(el);return el;});const boxes=nodes.map(el=>el.getBoundingClientRect().toJSON());nodes.forEach(el=>el.remove());return boxes;});
 assert.ok(before[0].top<before[1].bottom&&before[0].bottom>before[1].top,'negative control must detect original overlap');
 fs.writeFileSync(path.join(out,'original-overlap.json'),JSON.stringify(before,null,2)+'\n');
 // Overlay never intercepts picking; show/hide restores exactly the same result.
 await p.locator('#track-mountain').click({position:{x:192,y:120}});const picked=(await state(p)).selected;
 await p.locator('#track-ray-button').click();await p.locator('#track-mountain').click({position:{x:192,y:120}});assert.deepEqual((await state(p)).selected,picked);
 await p.locator('#track-marks').click();assert.equal(await p.locator('#track-overlay *').count(),0);await p.locator('#track-ray-button').click();assert.equal((await state(p)).marks,true);assert.equal(await p.locator('[data-ray-label]').count(),2);
 await p.locator('#track-rays').uncheck();await settle(p);assert.equal(await p.locator('[data-ray-label]').count(),0);assert.match(await p.locator('#track-ray-status').textContent(),/已隐藏/);
 await p.locator('#track-depth summary').click();await p.setViewportSize({width:1366,height:900});await choose(p,'s12');
 checks.push('ray text/badge bounds, geographic first-hit projection, all A/S05/S06/B at 320/390/landscape/desktop; retained resize; original-overlap negative control; visible opt-in; toggle pixels and picking');
 await p.locator('#track-control summary').click();await p.locator('#track-raised').click();await wait(p,'A_raised_to_B_eye');await evidence(p,track.controls[0]);assert.equal((await state(p)).pathIndex,12);await p.locator('#track-hold').focus();await p.keyboard.down('Space');await wait(p,'s00');await p.keyboard.up('Space');await wait(p,'A_raised_to_B_eye');await p.screenshot({path:path.join(out,'raised-A.jpg'),type:'jpeg',quality:84});await p.locator('#track-resume').click();await wait(p,'s12');
 await p.locator('#track-distance').focus();await p.keyboard.press('Home');await wait(p,'s00');
 for(let i=1;i<13;i++){await p.keyboard.press('ArrowRight');await wait(p,track.stations[i].id);close(Number(await p.locator('#track-distance').inputValue()),track.stations[i].distance_from_A_m,1e-9);}
 await p.keyboard.press('ArrowLeft');await wait(p,'s11');await p.keyboard.press('End');await wait(p,'s12');checks.push('native keys walk every nonuniform station; Home/End');
 // Actual range mouse coordinates select nearest metric distance, rather than uniform indices.
 const range=await p.locator('#track-distance').boundingBox();const x=range.x+8+(range.width-16)*20.5/track.stations.at(-1).distance_from_A_m;await p.mouse.click(x,range.y+range.height/2);await wait(p,'s06');
 await p.keyboard.press('Home');await wait(p,'s00');await p.mouse.move(range.x+8,range.y+range.height/2);await p.mouse.down();await p.mouse.move(range.x+range.width-8,range.y+range.height/2,{steps:20});await p.mouse.up();await wait(p,'s12');checks.push('metric range click at 20.5 m snaps S06');
 await choose(p,'s12');await p.locator('#track-hold').focus();await p.keyboard.down('Space');await wait(p,'s00');await p.keyboard.up('Space');await wait(p,'s12');
 await p.keyboard.down('Enter');await wait(p,'s00');await p.locator('#track-distance').focus();await wait(p,'s12');await p.keyboard.up('Enter');
 await p.locator('#track-hold').scrollIntoViewIfNeeded();let b=await p.locator('#track-hold').boundingBox();await p.mouse.move(b.x+b.width/2,b.y+b.height/2);await p.mouse.down();await wait(p,'s00');await p.mouse.move(2,2);await p.mouse.up();await wait(p,'s12');checks.push('hold keyboard keyup/blur and captured pointer release outside');
 const session=await c.newCDPSession(p);b=await p.locator('#track-hold').boundingBox();if(b.y<0){await p.locator('#track-hold').scrollIntoViewIfNeeded();b=await p.locator('#track-hold').boundingBox();}
 await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:b.x+b.width/2,y:b.y+b.height/2}]});await wait(p,'s00');await session.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});await wait(p,'s12');checks.push('native touch hold and cancel');
 for(const viewport of [{width:1366,height:768},{width:1920,height:1080},{width:390,height:844},{width:320,height:740},{width:844,height:390},{width:667,height:375},{width:768,height:1024}]){
  await p.setViewportSize(viewport);await settle(p);await choose(p,'s12');await evidence(p,track.stations[12]);
  if(viewport.width===390){await p.locator('#track-distance').scrollIntoViewIfNeeded();const b=await p.locator('#track-distance').boundingBox(),y=b.y+b.height/2;await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:b.x+8,y}]});for(let i=1;i<=8;i++)await session.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:b.x+8+(b.width-16)*i/8,y}]});await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await wait(p,'s12');checks.push('native touch drag on the metric range');}
  await p.locator('#track-prev').tap();await wait(p,'s11');await p.locator('#track-next').tap();await wait(p,'s12');
  await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(out,`view-${viewport.width}x${viewport.height}.jpg`),type:'jpeg',quality:84,fullPage:viewport.width<500});
  if(viewport.width===390)await p.screenshot({path:path.join(out,'mobile-first-screen.jpg'),type:'jpeg',quality:85});
  const box=await p.locator('#track-stage').boundingBox();layouts.push({viewport,box});
 }
 // Keep B selected while resizing; do not let choose()/render mask ResizeObserver or layout defects.
 await p.setViewportSize({width:844,height:390});await settle(p);await choose(p,'s12');
 for(const viewport of [{width:1280,height:480},{width:1600,height:400},{width:1024,height:500},{width:650,height:375},{width:844,height:390}]){
  await p.setViewportSize(viewport);await settle(p);assert.equal((await state(p)).displayed.id,'s12');await evidence(p,track.stations[12]);
  const bounds=await p.locator('#track-overlay [data-point="near"]').evaluate(el=>{const r=el.getBoundingClientRect(),stage=document.querySelector('#track-stage').getBoundingClientRect();return{inset:stage.bottom-r.bottom,stage:stage.toJSON()};});
  assert.ok(bounds.inset>=9,JSON.stringify({viewport,bounds}));
  layouts.push({viewport,retainedStation:'s12',...bounds});
  if(viewport.width===1280){await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(out,'retained-B-1280x480.jpg'),type:'jpeg',quality:85,fullPage:true});}
 }
 checks.push('B retained across wide short resize; whole near marker has9px margin');
 // Browser layout zoom (CSS zoom changes geometry) plus compositor pinch zoom; rotate without reselecting.
 await p.setViewportSize({width:1366,height:900});await p.evaluate(()=>document.documentElement.style.zoom='2');await settle(p);await evidence(p,track.stations[12]);await p.locator('#track-prev').click();await wait(p,'s11');await p.evaluate(()=>document.documentElement.style.zoom='');await choose(p,'s12');
 await session.send('Emulation.setPageScaleFactor',{pageScaleFactor:1.5});await p.locator('#track-marks').focus();await p.keyboard.press('Enter');assert.equal((await state(p)).marks,false);await p.keyboard.press('Enter');await session.send('Emulation.setPageScaleFactor',{pageScaleFactor:1});checks.push('200% layout zoom, pinch zoom and viewport rotation');
 await choose(p,'s06');await p.locator('#track-depth summary').click();await p.locator('#track-depth').scrollIntoViewIfNeeded();await p.screenshot({path:path.join(out,'s06-depth-readings.jpg'),type:'jpeg',quality:85});await choose(p,'s12');await p.locator('#track-rays').check();await p.locator('#track-mountain').focus();await p.keyboard.press('Enter');assert.ok((await state(p)).selected);assert.match(await p.locator('#track-pick-note').textContent(),/非精确点击交点/);
 await p.locator('#track-marks').click();assert.equal(await p.locator('#track-overlay *').count(),0);await p.locator('#track-marks').click();
 await p.locator('.method-link').click();await p.locator('[data-return-scene]').click();assert.equal(await p.evaluate(()=>document.activeElement.id),'track-distance');assert.equal((await state(p)).displayed.id,'s12');assert.match(p.url(),/mode=parallax/);checks.push('approximate pick, clean view, ray probe and method return preserves mode');
 await p.locator('#mode-eyes').click();await p.waitForFunction(()=>namcha.ready);for(const id of ['max_line','max_stencil','terrain_low_40km','west_8_12km','north30','legacy_false']){await p.evaluate(id=>namcha.choose(id),id);assert.equal(await p.evaluate(()=>namcha.snapshot().id),id);}
 await p.locator('.method-link').click();await p.locator('[data-return-scene]').click();assert.equal(await p.evaluate(()=>document.body.dataset.namchaMode),'eyes');await p.locator('#mode-parallax').click();await wait(p,'s12');checks.push('six legacy eyes and roundtrip mode retain state');
 for(const href of ['/','/gongga.html','/namcha.html'])assert.equal(await p.locator(`.site-header nav a[href="${href}"]`).count(),1);
 await p.locator('.site-header nav a[href="/gongga.html"]').click();await p.waitForFunction(()=>!!window.gongga?.snapshot());await p.locator('.site-header nav a[href="/"]').click();await p.waitForFunction(()=>!!window.experiment);await p.locator('.site-header nav a[href="/namcha.html"]').click();await wait(p,'s00');checks.push('three-mountain navigation');
 await c.close();
 // HTTP 200 is insufficient: reject owner-reported missing visibility, a valid
 // but changed classification, and even semantically identical changed bytes.
 const missing=structuredClone(track);delete missing.stations[6].points.far_front_B10.los.visible;
 const flipped=structuredClone(track);flipped.stations[6].points.far_front_B10.los.visible=false;
 for(const [name,body]of [['missing-visible',JSON.stringify(missing)],['flipped-visible',JSON.stringify(flipped)],['extra-newline',Buffer.concat([trackBytes,Buffer.from('\n')])]]){
  const m=await make({width:320,height:680}),loads=[];
  m.p.on('request',r=>loads.push(new URL(r.url()).pathname));
  await m.p.route('**/namcha-track/track.json',route=>route.fulfill({status:200,contentType:'application/json',body}),{times:1});
  await m.p.goto(origin+'/namcha.html');await m.p.waitForFunction(()=>!!namchaParallax.snapshot().error);await unpublished(m.p);
  assert.match((await state(m.p)).error,/眼位清单校验失败/);assert.equal(await m.p.locator('#track-retry').isVisible(),true);
  const retryBox=await m.p.locator('#track-retry').boundingBox();assert.ok(retryBox.y>=0&&retryBox.y+retryBox.height<=680,'metadata failure retry must be visible on the first mobile screen');
  assert.match(await m.p.locator('#track-frame').textContent(),/未能打开/);
  assert.deepEqual(loads.filter(url=>url.endsWith('.bin.gz')),[],'unverified metadata must not start frame requests');
  await m.p.evaluate(()=>{namchaParallax.choose('s06');document.querySelector('#track-hold').click();});await unpublished(m.p);
  await m.p.screenshot({path:path.join(out,`metadata-${name}-rejected.jpg`),type:'jpeg',quality:85});
  await m.p.locator('#track-retry').click();await wait(m.p,'s00');await evidence(m.p,track.stations[0]);
  await m.p.locator('[data-station=s06]').click();await wait(m.p,'s06');await evidence(m.p,track.stations[6]);assert.match(await m.p.locator('.track-far').textContent(),/有限检查通/);
  await m.p.locator('[data-station=s05]').click();await wait(m.p,'s05');await evidence(m.p,track.stations[5]);assert.match(await m.p.locator('.track-far').textContent(),/被挡/);
  metadataChecks.push({name,status:200,rejected:true,noPublishedData:true,noFrameRequests:true,retryRestores:['s00','s06-visible','s05-blocked']});
  await m.c.close();
 }
 // Hold a completed metadata digest across deactivation/reactivation and
 // overlapping activate() calls. Only the current frame request may publish.
 const md=await make(),mdRequests=[];
 md.p.on('request',r=>{if(r.url().endsWith('/namcha-track/track.json'))mdRequests.push(r.url());});
 await md.p.addInitScript(()=>{const digest=crypto.subtle.digest.bind(crypto.subtle);let first=true;crypto.subtle.digest=async(...args)=>{const hash=await digest(...args);if(first){first=false;window.__metadataHeld=true;await new Promise(resolve=>window.__resumeMetadata=resolve);}return hash;};});
 await md.p.goto(origin+'/namcha.html');await md.p.waitForFunction(()=>window.__metadataHeld);await unpublished(md.p);
 await md.p.locator('#mode-eyes').click();await md.p.waitForFunction(()=>namcha.ready);
 await md.p.evaluate(()=>window.__resumeMetadata());await settle(md.p);await unpublished(md.p);assert.equal((await state(md.p)).enabled,false);
 await md.p.locator('#mode-parallax').click();await wait(md.p,'s00');await evidence(md.p,track.stations[0]);
 await choose(md.p,'s06');await evidence(md.p,track.stations[6]);assert.equal(mdRequests.length,1,'verified shared metadata promise is reused without another lock or metadata request');await md.c.close();
 const overlap=await make();let metadataRequestCount=0;
 overlap.p.on('request',r=>{if(r.url().endsWith('/namcha-track/track.json'))metadataRequestCount++;});
 await overlap.p.addInitScript(()=>{const digest=crypto.subtle.digest.bind(crypto.subtle);let first=true;crypto.subtle.digest=async(...args)=>{const hash=await digest(...args);if(first){first=false;window.__metadataHeld=true;await new Promise(resolve=>window.__resumeMetadata=resolve);}return hash;};});
 await overlap.p.goto(origin+'/namcha.html');await overlap.p.waitForFunction(()=>window.__metadataHeld);await unpublished(overlap.p);
 await overlap.p.evaluate(()=>{document.querySelector('#mode-parallax').click();document.querySelector('#mode-parallax').click();window.__resumeMetadata();});await wait(overlap.p,'s00');
 assert.equal(metadataRequestCount,1);assert.equal(await overlap.p.locator('[data-station]').count(),4);await evidence(overlap.p,track.stations[0]);await overlap.c.close();
 metadataChecks.push({name:'digest-held-mode-roundtrip',passed:true,metadataRequests:mdRequests.length},{name:'overlapping-activation',passed:true,metadataRequests:metadataRequestCount});
 checks.push('HTTP200 missing/changed/byte-different metadata rejects before publication or frame fetch; retry restores exact S00/S06/S05; metadata digest across modes and overlapping activation');
 // Delay completion after a real response/digest (abort cannot undo it); complete an obsolete load after S06.
 const r=await make();await r.p.goto(origin+'/namcha.html');await wait(r.p,'s00');
 await r.p.evaluate(()=>{const original=crypto.subtle.digest.bind(crypto.subtle);window.__pauseNextDigest=true;crypto.subtle.digest=async(...args)=>{const hash=await original(...args);if(window.__pauseNextDigest){window.__pauseNextDigest=false;window.__digestHeld=true;await new Promise(resolve=>window.__resumeDigest=resolve);}return hash;};});
 await r.p.locator('[data-station=s05]').click();await r.p.waitForFunction(()=>window.__digestHeld);assert.equal((await state(r.p)).displayed.id,'s00');assert.equal((await state(r.p)).pending,'s05');assert.match(await r.p.locator('#track-frame').textContent(),/A · S00/);
 await r.p.locator('[data-station=s06]').click();await wait(r.p,'s06');const beforeLate=await canvasHash(r.p);await r.p.evaluate(()=>window.__resumeDigest());await r.p.waitForTimeout(100);assert.equal((await state(r.p)).displayed.id,'s06');assert.equal((await state(r.p)).cache.includes('s05'),false);assert.equal(await canvasHash(r.p),beforeLate);
 await r.p.route('**/namcha-track/s07.bin.gz',route=>route.fulfill({status:503,body:'probe'}));await r.p.evaluate(()=>namchaParallax.choose('s07'));await r.p.waitForFunction(()=>!!namchaParallax.snapshot().error);assert.equal((await state(r.p)).displayed.id,'s06');assert.match(await r.p.locator('#track-frame').textContent(),/S06/);await r.p.unroute('**/namcha-track/s07.bin.gz');await r.p.locator('#track-retry').click();await wait(r.p,'s07');
 await r.p.route('**/namcha-track/s08.bin.gz',route=>route.fulfill({status:200,body:'corrupt'}));await r.p.evaluate(()=>namchaParallax.choose('s08'));await r.p.waitForFunction(()=>!!namchaParallax.snapshot().error);assert.equal((await state(r.p)).displayed.id,'s07');assert.match((await state(r.p)).error,/identity mismatch/);await r.p.unroute('**/namcha-track/s08.bin.gz');await r.p.locator('#track-retry').click();await wait(r.p,'s08');
 // Fast switching while returning from hold and changing modes must not revive a late A.
 await r.p.evaluate(()=>{for(const id of ['s02','s11','s01','s09','s12'])namchaParallax.choose(id);});await wait(r.p,'s12');
 await r.p.locator('#track-hold').focus();await r.p.keyboard.down('Space');await r.p.locator('#mode-eyes').click();await r.p.keyboard.up('Space');await r.p.locator('#mode-parallax').click();await wait(r.p,'s12');assert.equal((await state(r.p)).holding,false);await r.c.close();checks.push('late response, rapid switching, 503/corruption retry and mode switch during hold');
 const m=await make();await m.p.route('**/namcha-track/track.json',route=>route.fulfill({status:503,body:'probe'}));await m.p.goto(origin+'/namcha.html');await m.p.waitForFunction(()=>!!namchaParallax.snapshot().error);assert.equal(await m.p.locator('#track-retry').isVisible(),true);await m.p.unroute('**/namcha-track/track.json');await m.p.locator('#track-retry').click();await wait(m.p,'s00');await m.c.close();checks.push('initial metadata failure recovers');
 const legacy=await make();await legacy.p.route('**/namcha/scene.json',route=>route.fulfill({status:503,body:'probe'}));await legacy.p.goto(origin+'/namcha.html?mode=eyes');await legacy.p.locator('#legacy-retry').waitFor({state:'visible'});
 await legacy.p.locator('#mountain').click();await legacy.p.locator('#mountain').focus();await legacy.p.keyboard.press('Enter');assert.equal(await legacy.p.evaluate(()=>namcha.ready),false);
 await legacy.p.unroute('**/namcha/scene.json');await legacy.p.locator('#legacy-retry').click();await legacy.p.waitForFunction(()=>namcha.ready);await legacy.p.locator('#mountain').click({position:{x:100,y:200}});assert.equal(await legacy.p.locator('#legacy-retry').isVisible(),false);await legacy.c.close();checks.push('legacy scene503 ignores picking and retries successfully');
 assert.equal(new Set([...frames.slice(0,13),frames.find(f=>f.id==='A_raised_to_B_eye')].map(f=>f.canvas_sha256)).size,14,'all actual station/control images are distinct');assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 assert.equal(requests.some(url=>url.endsWith('/products.json')),false,'reviewed metadata identity is bundled; no runtime lock fetch');
 fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify({browser:await browser.version(),mode:'production',frames,layouts,rayLayouts,markerComparisons,directionNegativeControls,metadataChecks,checks,errors,external},null,2)+'\n');
}finally{
 // Release the preview even if browser teardown fails; report success only
 // after both resources have closed.
 try{server?.httpServer?.closeAllConnections();await server?.close();}finally{await browser?.close();}
}
console.log(`Verified ${frames.length} frame/layout combinations; ${checks.length} interaction groups. Evidence: ${out}`);
