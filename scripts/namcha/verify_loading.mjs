// Real Chrome fault injection for the six-eye initialization boundary.
// Imported by verify_browser; every context and held response belongs to this run.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {gunzipSync,gzipSync} from 'node:zlib';

const settle = p => p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
const eyeIds = ['max_line', 'max_stencil', 'west_8_12km', 'terrain_low_40km', 'legacy_false', 'north30'];
const details = Object.fromEntries(eyeIds.map(id => [id, JSON.parse(fs.readFileSync(new URL(`../../public/namcha/${id}.json`, import.meta.url)))]));
const snapshot = p => p.evaluate(() => {
  const s = namcha.snapshot();
  return { ready: namcha.ready, loadState: s.loadState, error: s.error, id: s.id, mode: s.mode, marks: s.marks,
    selected: s.selected, station: s.station?.id ?? null, projection: !!s.projection,
    controls: document.querySelectorAll('#stations button').length,
    readouts: ['drop','angle','status','story','position','coords','control','independent','trials','ray-note','curve-note','scene-bearing','angle-labels'].map(id=>document.getElementById(id).textContent),
    profile: document.querySelector('#profile').childElementCount,
    painted: ['mountain','map'].map(id=>{const c=document.getElementById(id);return c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(v=>v!==0);}),
    curve: document.querySelector('#curve').childElementCount, map: document.querySelector('#map-overlay').childElementCount,
    overlay: document.querySelector('#overlay').childElementCount,
    canvasSize: [document.querySelector('#mountain').width, document.querySelector('#mountain').height],
    curveViewBox: document.querySelector('#curve').getAttribute('viewBox'),
    title: document.querySelector('#scene-title').textContent, note: document.querySelector('#surface-note').textContent,
    busy: document.querySelector('#mountain').getAttribute('aria-busy'),
    retry: !document.querySelector('#legacy-retry').hidden };
});

export async function verifyLegacyLoading(browser, origin, out) {
  const checks = [], errors = [], expectedErrors = [], requests = [];
  async function make() {
    const context = await browser.newContext({ viewport: { width: 1366, height: 768 }, hasTouch: true, deviceScaleFactor: 1 });
    await context.route('**/*', route => {
      assert.equal(new URL(route.request().url()).origin, origin, 'no external requests');
      requests.push(new URL(route.request().url()).pathname);
      return route.continue();
    });
    const page = await context.newPage(); page.setDefaultTimeout(10000);
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error') expectedErrors.push(m.text()); });
    return { context, page };
  }
  async function stressBlocked(p) {
    const before = await snapshot(p);
    assert.equal(before.ready, false); assert.equal(before.controls, 0);
    assert.equal(before.station, null); assert.equal(before.projection, false);
    assert.equal(before.curve + before.map + before.overlay + before.profile, 0);
    assert.ok(before.readouts.every(v=>v===''), 'failed/loading readouts must be empty');
    assert.deepEqual(before.painted,[false,false], 'failed/loading canvases must be cleared');
    assert.equal(await p.locator('#negative').isDisabled(), true);
    assert.equal(await p.locator('#perturb').isDisabled(), true);
    for (const selector of ['#negative', '#perturb', '#marks', '#radius', '#band', '#mountain', '#curve', '#map']) {
      await p.locator(selector).scrollIntoViewIfNeeded();
      const box = await p.locator(selector).boundingBox();
      assert.ok(box?.width && box?.height, selector);
      await p.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
      await p.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
    }
    await p.locator('#mountain').focus();
    for (const key of ['Enter', 'Space', 'ArrowDown', 'ArrowRight']) await p.keyboard.press(key);
    // Also exercise stale callbacks / public API that native disabled buttons prevent.
    await p.evaluate(async () => {
      for (const id of ['negative', 'perturb', 'marks', 'radius', 'band', 'mountain', 'curve', 'map-overlay', 'stations']) {
        const el = document.getElementById(id);
        el.dispatchEvent(new MouseEvent('click', { bubbles: true }));
        el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        el.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }));
      }
      for (const id of ['legacy_false', 'north30', 'max_line']) await namcha.choose(id);
    });
    for (const viewport of [{ width: 390, height: 844 }, { width: 1366, height: 768 }]) {
      await p.setViewportSize(viewport); await settle(p);
    }
    await p.locator('#mode-eyes').focus();
    const tabs = [];
    for (let i = 0; i < 8; i++) {
      await p.keyboard.press('Tab');
      tabs.push(await p.evaluate(() => ({ id: document.activeElement.id, blocked: !!document.activeElement.closest('#legacy-experiment') && document.activeElement.id !== 'legacy-retry' })));
    }
    assert.ok(tabs.every(t => !t.blocked), JSON.stringify(tabs));
    await p.locator('.method-link').focus(); await p.keyboard.press('Enter');
    await p.locator('[data-return-scene]').focus(); await p.keyboard.press('Enter');
    assert.equal(await p.evaluate(() => document.activeElement.id), before.loadState === 'failed' ? 'legacy-retry' : 'mode-eyes');
    const after = await snapshot(p);
    assert.deepEqual(after, before, 'all blocked operations preserve load state, empty frame and status copy');
    return { state: after, nativeMouse: true, nativeTouch: true, nativeKeys: true, callbacksAndAPI: true, resize: true, tabs, methodReturn: true };
  }
  async function complete(p) {
    await p.waitForFunction(() => namcha.ready);
    assert.equal(await p.locator('#stations button').count(), 4);
    assert.equal(await p.locator('#mountain').getAttribute('aria-busy'), 'false');
    assert.equal(await p.locator('#negative').isEnabled(), true);
    for (const id of eyeIds) {
      await p.evaluate(id => namcha.choose(id), id);
      assert.deepEqual(await p.evaluate(() => namcha.snapshot().station), details[id], `complete original detail: ${id}`);
      assert.ok(await p.locator('#overlay .target').count());
      assert.ok(await p.locator('#curve .cluster-hit').count());
      assert.ok(await p.locator('#map-overlay [data-id]').count());
      assert.ok(await p.locator('#profile .profile-ray').count());
    }
    await p.locator('#stations [data-id=max_line]').tap();
    await p.locator('#perturb').focus(); await p.keyboard.press('Enter');
    assert.equal(await p.evaluate(() => namcha.snapshot().id), 'north30');
    await p.locator('#negative').tap();
    assert.equal(await p.evaluate(() => namcha.snapshot().id), 'legacy_false');
    await p.locator('#map-overlay [data-id=terrain_low_40km]').tap();
    assert.equal(await p.evaluate(() => namcha.snapshot().id), 'terrain_low_40km');
    await p.locator('#curve [data-id=west_8_12km]').focus(); await p.keyboard.press('Enter');
    assert.equal(await p.evaluate(() => namcha.snapshot().id), 'west_8_12km');
    await p.locator('#mountain').focus(); await p.keyboard.press('Space');
    assert.ok(await p.evaluate(() => namcha.snapshot().selected));
    return { completeSixDetails: true, controls: 4, nativePerturb: true, negative: true, map: true, curve: true, pick: true };
  }

  // Hold real requests before returning 503, including the final map and resources
  // that fail before/during the concurrent station work.
  for (const [i, resource] of ['map.bin.gz', 'scene.json', 'curves.json', 'independent.json', 'max_line.json', 'north30.bin.gz'].entries()) {
    const { context, page } = await make();
    let release; const held = new Promise(r => { release = r; });
    const pattern = `**/namcha/${resource}`;
    try {
      await page.route(pattern, async route => {
        await page.evaluate(() => { window.__resourceHeld = true; });
        await held; await route.fulfill({ status: 503, body: 'injected resource failure' });
      });
      await page.goto(origin + '/namcha.html?mode=eyes');
      await page.waitForFunction(() => window.__resourceHeld && namcha.snapshot().loadState === 'loading');
      const loading = await stressBlocked(page);
      release();
      await page.waitForFunction(() => namcha.snapshot().loadState === 'failed');
      assert.match(await page.locator('#surface-note').textContent(), new RegExp(resource.replaceAll('.', '\\.')));
      assert.match(await page.locator('#surface-note').textContent(), /503/);
      const failed = await stressBlocked(page);
      if (i === 0) await page.screenshot({ path: path.join(out, 'six-eyes-map-failed.jpg'), type: 'jpeg', quality: 82 });
      await page.unroute(pattern);
      const recovery = i % 2 ? 'mode roundtrip' : 'retry';
      if (i % 2) {
        await page.locator('#mode-parallax').click();
        await page.waitForFunction(() => namchaParallax.snapshot().ready && !namchaParallax.snapshot().pending);
        await page.locator('#mode-eyes').click();
      } else {
        await page.locator('#legacy-retry').focus(); await page.keyboard.press('Enter');
      }
      const restored = await complete(page);
      checks.push({ resource, loading, failed, recovery, restored });
      console.log(`PASS six-eye pending/503/recovery: ${resource} (${recovery})`);
    } finally { release(); await context.close(); }
  }

  // HTTP success is not a complete consumer contract. Test both visible and
  // hidden completion, including duplicate IDs and mismatched detail identity.
  const sceneData=JSON.parse(fs.readFileSync(new URL('../../public/namcha/scene.json',import.meta.url)));
  const curvesData=JSON.parse(fs.readFileSync(new URL('../../public/namcha/curves.json',import.meta.url)));
  const noNine={...details.max_stencil};delete noNine.stencil_trials;
  const noLine={...details.max_line};delete noLine.stencil_trials;
  const rawMap=gunzipSync(fs.readFileSync(new URL('../../public/namcha/map.bin.gz',import.meta.url)));
  const mapWithoutLight=gzipSync(rawMap.subarray(0,40+2*rawMap.readUInt32LE(0)*rawMap.readUInt32LE(4)));
  const hash=b=>createHash('sha256').update(b).digest('hex');
  const independentData=JSON.parse(fs.readFileSync(new URL('../../public/namcha/independent.json',import.meta.url)));
  const conflict=structuredClone(independentData);conflict.max_line.visible=false;
  const northConflict=structuredClone(independentData);northConflict.max_line.stencil_trials[1].visible=true;northConflict.max_line.stencil_trials[1].primary_visible=true;
  const blank=gunzipSync(fs.readFileSync(new URL('../../public/namcha/max_line.bin.gz',import.meta.url)));blank.fill(0,24,24+1202*4);
  const wrong=fs.readFileSync(new URL('../../public/namcha/terrain_low_40km.bin.gz',import.meta.url));
  async function bindScene(page,resource,body){
    const manifest=structuredClone(sceneData);
    if(resource.endsWith('.bin.gz')&&resource!=='map.bin.gz'){const st=manifest.stations.find(s=>s.surface_file===resource);st.surface_sha256=hash(body);st.surface_bytes=body.length;}
    else if(resource==='map.bin.gz')manifest.map_sha256=hash(body);
    else if(['curves.json','independent.json'].includes(resource))manifest[resource.split('.')[0]+'_sha256']=hash(body);
    else manifest.stations.find(s=>resource===s.id+'.json').detail_sha256=hash(body);
    await page.route('**/namcha/scene.json',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(manifest)}));
  }
  const malformed=[
    {name:'wrong station gzip',resource:'max_line.bin.gz',body:wrong,bind:false},
    {name:'wrong station auto decoded',resource:'max_line.bin.gz',body:wrong,bind:false,encoding:'gzip'},
    {name:'all empty surface offsets',resource:'max_line.bin.gz',body:gzipSync(blank)},
    {name:'independent classification conflict',resource:'independent.json',data:conflict},
    {name:'north30 classification conflict',resource:'north30.json',data:{...details.north30,visible:true}},
    {name:'missing curve sequences',resource:'curves.json',data:curvesData.map(c=>({band_start_km:c.band_start_km,band_end_km:c.band_end_km}))},
    {name:'missing nine-point trials',resource:'max_stencil.json',data:noNine},
    {name:'missing single-line trials',resource:'max_line.json',data:noLine},
    {name:'noncontiguous bands',resource:'curves.json',data:curvesData.map((c,i)=>i===2?{...c,band_start_km:2}:c)},
    {name:'missing map lighting',resource:'map.bin.gz',body:mapWithoutLight},
    {name:'missing north30',resource:'scene.json',data:{...sceneData,stations:sceneData.stations.filter(s=>s.id!=='north30')}},
    {name:'duplicate station',resource:'scene.json',data:{...sceneData,stations:sceneData.stations.map(s=>s.id==='north30'?sceneData.stations[0]:s)}},
    {name:'empty independent',resource:'independent.json',data:{}},
    {name:'mismatched detail',resource:'north30.json',data:{...details.north30,id:'max_line'}},
  ];
  for(const hidden of [false,true])for(const bad of malformed){
    const {context,page}=await make();let release;const held=new Promise(r=>{release=r;});
    const pattern=`**/namcha/${bad.resource}`;
    try{
      const body=bad.body??Buffer.from(JSON.stringify(bad.data));
      if(bad.resource!=='scene.json'&&bad.bind!==false)await bindScene(page,bad.resource,body);
      await page.route(pattern,async route=>{await page.evaluate(()=>{window.__resourceHeld=true;});await held;await route.fulfill({status:200,contentType:bad.body?'application/gzip':'application/json',headers:bad.body?{'content-encoding':bad.encoding??'identity'}:{},body});});
      await page.goto(origin+'/namcha.html?mode=eyes');await page.waitForFunction(()=>window.__resourceHeld);
      if(hidden)await page.locator('#mode-parallax').click();
      release();await page.waitForFunction(()=>namcha.snapshot().loadState==='failed');
      assert.equal(await page.evaluate(()=>namcha.ready),false);
      if(hidden){await page.locator('#mode-eyes').click();await page.waitForFunction(()=>namcha.snapshot().loadState==='failed');}
      const failed=await stressBlocked(page);
      assert.match(failed.state.note,/六眼位数据不完整/);
      if(bad.bind!==false)assert.doesNotMatch(failed.state.note,/身份或长度不符/,'updated scene identity must reach semantic validation');
      if(bad.resource==='map.bin.gz')assert.match(failed.state.note,/map\.bin\.gz.*尺寸或完整字节数/);
      await page.unroute(pattern);await page.unroute('**/namcha/scene.json');await page.locator('#legacy-retry').click();
      const restored=await complete(page);
      checks.push({case:'HTTP 200 incomplete data',variant:bad.name,hidden,failed,restored});
      console.log(`PASS six-eye HTTP 200 ${bad.name}, hidden=${hidden}`);
    }finally{release();await context.close();}
  }
  // Real gzip Content-Encoding is decoded by Chrome before the fetch consumer.
  {
    const {context,page}=await make();
    try{
      await page.route(/\/namcha\/.*\.bin\.gz$/,route=>route.fulfill({status:200,headers:{'content-encoding':'gzip'},body:fs.readFileSync(new URL('../../public'+new URL(route.request().url()).pathname,import.meta.url))}));
      await page.goto(origin+'/namcha.html?mode=eyes');const restored=await complete(page);
      checks.push({case:'all binary resources HTTP auto decompressed',restored});
      console.log('PASS HTTP auto decompressed six-eye binaries');
    }finally{await context.close();}
  }
  {
    const {context,page}=await make();
    try{
      await page.addInitScript(()=>Object.defineProperty(crypto,'subtle',{value:undefined,configurable:true}));
      await page.goto(origin+'/namcha.html?mode=eyes');await page.waitForFunction(()=>namcha.snapshot().loadState==='failed');
      const failed=await stressBlocked(page);assert.match(failed.state.note,/Web Crypto.*localhost.*HTTPS/);
      await page.evaluate(()=>delete crypto.subtle);await page.locator('#legacy-retry').click();const restored=await complete(page);
      checks.push({case:'missing Web Crypto explicit failure and retry',failed,restored});
    }finally{await context.close();}
  }
  // Explicit null means a legal empty band, with the prior cumulative optimum.
  {
    const {context,page}=await make();
    try{
      const legal=structuredClone(curvesData),emptied=[];
      for(const kind of ['line','stencil']){
        const i=legal.findIndex((c,i)=>i>0&&c[kind].drop_m<=legal[i-1]['radius_'+kind].drop_m);
        assert.ok(i>0);legal[i][kind]=null;emptied.push({kind,band:i+1});
      }
      await bindScene(page,'curves.json',Buffer.from(JSON.stringify(legal)));
      await page.route('**/namcha/curves.json',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(legal)}));
      await page.goto(origin+'/namcha.html?mode=eyes');const restored=await complete(page);
      assert.ok(await page.locator('#curve .sample').count());
      checks.push({case:'explicit null bands remain valid',emptied,restored});
      console.log('PASS explicit null bands with intact cumulative envelope');
    }finally{await context.close();}
  }
  // Validated hidden data still needs a recoverable first visible draw. Throw
  // after update wrote readings, proving cleanup removes already-published UI.
  {
    const {context,page}=await make();let release;const held=new Promise(r=>{release=r;});
    try{
      await page.addInitScript(()=>{
        const original=CanvasRenderingContext2D.prototype.drawImage;
        CanvasRenderingContext2D.prototype.drawImage=function(...args){
          if(this.canvas.id==='mountain'&&!window.__legacyDrawFailed){window.__legacyDrawFailed=true;throw Error('injected first-visible draw failure');}
          return original.apply(this,args);
        };
      });
      await page.route('**/namcha/map.bin.gz',async route=>{await page.evaluate(()=>{window.__resourceHeld=true;});await held;await route.continue();});
      await page.goto(origin+'/namcha.html?mode=eyes');await page.waitForFunction(()=>window.__resourceHeld);
      await page.locator('#mode-parallax').click();release();await page.waitForFunction(()=>namcha.ready);
      await page.unroute('**/namcha/map.bin.gz');await page.locator('#mode-eyes').click();
      await page.waitForFunction(()=>namcha.snapshot().loadState==='failed');
      const failed=await stressBlocked(page);
      assert.match(failed.state.note,/injected first-visible draw failure/);
      await page.locator('#legacy-retry').click();const restored=await complete(page);
      checks.push({case:'first visible draw failure after hidden completion',failed,restored});
      console.log('PASS first-visible draw cleanup and retry');
    }finally{release();await context.close();}
  }

  // Keep one request in flight across rapid mode switches; complete while hidden.
  {
    const { context, page } = await make(); let release;
    const held = new Promise(r => { release = r; }); let maps = 0, manifests = 0;
    page.on('request', r => { if (r.url().endsWith('/namcha/scene.json')) manifests++; });
    try {
      await page.route('**/namcha/map.bin.gz', async route => {
        maps++; await page.evaluate(() => { window.__resourceHeld = true; }); await held; await route.continue();
      });
      await page.goto(origin + '/namcha.html?mode=eyes'); await page.waitForFunction(() => window.__resourceHeld);
      for (let i = 0; i < 3; i++) {
        await page.locator('#mode-parallax').focus(); await page.keyboard.press('Enter');
        await page.locator('#mode-eyes').tap();
      }
      await page.locator('#mode-parallax').tap();
      await page.waitForFunction(() => namchaParallax.snapshot().ready && !namchaParallax.snapshot().pending);
      await page.evaluate(() => namchaParallax.choose('s06'));
      await page.waitForFunction(() => namchaParallax.snapshot().displayed?.id === 's06' && !namchaParallax.snapshot().pending);
      const track = await page.locator('#track-mountain').evaluate(c => c.toDataURL());
      release(); await page.waitForFunction(() => namcha.ready); await settle(page);
      assert.equal(await page.locator('#curve > *').count(), 0, 'hidden completion does not render a zero-width legacy view');
      const inactive = await snapshot(page);
      await page.evaluate(async () => {
        await namcha.choose('legacy_false');
        for (const id of ['negative', 'perturb', 'marks', 'radius', 'mountain']) document.getElementById(id).dispatchEvent(new MouseEvent('click', { bubbles: true }));
      });
      await page.setViewportSize({ width: 390, height: 844 }); await settle(page);
      await page.setViewportSize({ width: 1366, height: 768 }); await settle(page);
      assert.deepEqual(await snapshot(page), inactive, 'inactive legacy callbacks cannot mutate initialized state');
      assert.equal(await page.locator('#track-mountain').evaluate(c => c.toDataURL()), track);
      assert.equal(await page.evaluate(() => namchaParallax.snapshot().displayed.id), 's06');
      await page.locator('#mode-eyes').click(); const restored = await complete(page);
      assert.equal(maps, 1); assert.equal(manifests, 1);
      const retained = await snapshot(page);
      await page.locator('#mode-parallax').click();
      await page.waitForFunction(() => namchaParallax.snapshot().displayed?.id === 's06' && !namchaParallax.snapshot().pending);
      await page.evaluate(async () => {
        await namcha.choose('legacy_false');
        for (const el of document.querySelectorAll('#negative, #perturb, #marks, #radius, #curve .cluster-hit, #close-choices, #map-overlay [data-id], #curve-choices [data-id]')) el.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      });
      await page.setViewportSize({ width: 390, height: 844 }); await settle(page);
      await page.setViewportSize({ width: 1366, height: 768 }); await settle(page);
      assert.deepEqual(await snapshot(page), retained, 'already drawn inactive legacy view retains state and dimensions');
      assert.equal(await page.locator('#track-mountain').evaluate(c => c.toDataURL()), track);
      checks.push({ case: 'rapid mode switches, hidden completion and inactive callbacks', maps, manifests, retainedParallax: 's06', sameParallaxPixels: true, restored });
    } finally { release(); await context.close(); }
  }

  // A consumed response can finish application work even after abort. Hold the
  // old JSON parser, fail a sibling, retry fully, then release poisoned old data.
  {
    const { context, page } = await make();
    try {
      await page.addInitScript(() => {
        const original = Response.prototype.json;
        Response.prototype.json = async function (...args) {
          const data = await original.apply(this, args);
          if (this.url.endsWith('/namcha/max_line.json') && !window.__oldDetailHeld) {
            data.drop_m = -123;
            window.__oldDetailHeld = true;
            await new Promise(r => { window.__releaseOldDetail = r; });
            window.__oldDetailReleased = true;
          }
          return data;
        };
      });
      await page.route('**/namcha/north30.json', async route => {
        await page.waitForFunction(() => window.__oldDetailHeld);
        await route.fulfill({ status: 503, body: 'fail sibling after old detail is parsed' });
      });
      await page.goto(origin + '/namcha.html?mode=eyes');
      await page.waitForFunction(() => namcha.snapshot().loadState === 'failed');
      await page.unroute('**/namcha/north30.json');
      await page.locator('#legacy-retry').click();
      const restored = await complete(page);
      await page.evaluate(() => window.__releaseOldDetail());
      await page.waitForFunction(() => window.__oldDetailReleased); await settle(page);
      await page.evaluate(() => namcha.choose('max_line'));
      assert.deepEqual(await page.evaluate(() => namcha.snapshot().station), details.max_line);
      checks.push({ case: 'old parsed detail completes after successful retry', poisonedOldDrop: -123, actualDrop: details.max_line.drop_m, restored, noLatePublication: true });
    } finally {
      if (!page.isClosed()) await page.evaluate(() => window.__releaseOldDetail?.());
      await context.close();
    }
  }
  console.log('PASS six-eye hidden completion and old parsed-response isolation');
  assert.deepEqual(errors, []);
  assert.ok(expectedErrors.every(e => /503|六眼位数据不完整|Web Crypto|injected first-visible draw failure/.test(e)), JSON.stringify(expectedErrors));
  return { browser: await browser.version(), checks, errors, expectedErrors, requests: [...new Set(requests)] };
}
