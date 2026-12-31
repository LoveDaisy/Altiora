// Actual WebGL pixel/depth readback and UI checks; no image substitution.
// npm run build && node scripts/verify_local_cases.mjs [--dev] --out <external-dir>
import { chromium } from "playwright-core";
import { createServer } from 'vite';
import { preview } from './static-server.mjs';
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import assert from "node:assert/strict";
const flag = process.argv.indexOf("--out");
const out = flag < 0 ? fs.mkdtempSync(path.join(os.tmpdir(), "meili-local-")) : path.resolve(process.argv[flag+1]);
fs.mkdirSync(out, { recursive: true });
const dev = process.argv.includes("--dev");
const chrome = process.env.CHROME || ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(fs.existsSync);
assert.ok(chrome, "Set CHROME to an installed Chromium");
const reference = JSON.parse(fs.readFileSync(new URL("../research/hidden-valley/evidence/results.json", import.meta.url)));
let server, browser;
const errors = [], records = [], responsive = [];
try {
  server = dev ? await createServer({ server: { host: "127.0.0.1", port: 0 }, logLevel: "silent" })
    : await preview({ preview: { host: "127.0.0.1", port: 0 }, logLevel: "silent" });
  if (dev) await server.listen();
  const url = `http://127.0.0.1:${server.httpServer.address().port}`;
  browser = await chromium.launch({ executablePath: chrome, headless: true, args: ["--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 }, deviceScaleFactor: 1 });
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.route("**/*", route => new URL(route.request().url()).origin === url ? route.continue() : route.abort());
  const settle = () => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const screenshot = async name => { await page.evaluate(() => scrollTo(0,0)); await page.screenshot({ path: path.join(out, name+".jpg"), type: "jpeg", quality: 85, fullPage: true }); };
  await page.goto(url); await page.waitForFunction(() => !!window.experiment); await settle();
  await page.evaluate(() => {
    window.readRGB = () => {
      const gl = experiment.renderer.getContext();
      const p = new Uint8Array(gl.drawingBufferWidth * gl.drawingBufferHeight * 4);
      gl.readPixels(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight,gl.RGBA,gl.UNSIGNED_BYTE,p);
      return p;
    };
    window.diff = (a,b) => {
      let pixels = 0, maxChannel = 0, minX = Infinity, minY = Infinity, maxX = -1, maxY = -1;
      const w = experiment.renderer.domElement.width, h = experiment.renderer.domElement.height;
      for (let i = 0; i < a.length; i+=4) {
        const delta = Math.max(...[0,1,2,3].map(k => Math.abs(a[i+k]-b[i+k])));
        if (delta) { pixels++; maxChannel=Math.max(maxChannel,delta); const x=(i/4)%w,y=h-1-Math.floor(i/4/w); minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y); }
      }
      return { pixels, maxChannel, bounds: pixels ? [minX,minY,maxX,maxY] : null };
    };
    window.originalRGB = readRGB();
    window.captureCheckedDepth = (capture = () => experiment.captureDepth()) => {
      const e = experiment, draws = [], previous = e.mesh.onBeforeRender;
      e.mesh.onBeforeRender = function (...args) {
        const drawn = args[4];
        if (drawn !== e.mesh.material) draws.push({
          side: drawn.side, mainSide: e.mesh.material.side,
          shadowSide: e.mesh.customDepthMaterial.side,
          separateFromShadow: drawn !== e.mesh.customDepthMaterial,
        });
        previous.apply(this, args);
      };
      let pixels;
      try { pixels = capture(); } finally { e.mesh.onBeforeRender = previous; }
      if (draws.length !== 1 || draws.some(d => d.side !== d.mainSide || !d.separateFromShadow))
        throw Error(`Camera depth face audit failed: ${JSON.stringify(draws)}`);
      return { pixels, draws };
    };
    window.fixedCamera = { position:experiment.camera.position.toArray(), quaternion:experiment.camera.quaternion.toArray(), projection:experiment.camera.projectionMatrix.toArray() };
  });
  assert.equal(await page.evaluate(() => experiment.mode), "overall");
  // Negative control reproduces the old implementation after a real shadow
  // update. The draw observer must reject it, independently of pixel equality.
  const legacyDepthRejection = await page.evaluate(() => {
    const e = experiment, scene = e.mesh.parent;
    try {
      captureCheckedDepth(() => {
        e.renderer.shadowMap.needsUpdate = true;
        scene.overrideMaterial = e.mesh.customDepthMaterial;
        try { e.renderer.render(scene,e.camera); return readRGB(); }
        finally { scene.overrideMaterial = null; e.renderer.render(scene,e.camera); }
      });
    } catch (error) { return error.message; }
    return null;
  });
  assert.match(legacyDepthRejection,/Camera depth face audit failed/);
  assert.match(legacyDepthRejection,/"side":1,"mainSide":0/);
  await screenshot("opening");
  // Existing overall half-fill remains a distinct counterexample.
  await page.locator("#fill").evaluate(el => { el.value=50;el.dispatchEvent(new Event("input")); });
  const half = await page.evaluate(() => ({rise:experiment.sight.target.filled-experiment.originalValley.filled,visible:experiment.sight.visible}));
  assert.equal(half.visible,false); assert.ok(half.rise>717 && half.rise<719);
  await screenshot("overall-half");
  await page.locator("#mode-local").click();
  for (const name of ["hidden_dig","hidden_raise","visible_raise","raise_718","visible_718"]) {
    await page.selectOption("#local-case",name); await settle();
    assert.match(await page.locator("#local-metrics").textContent(),/线下面积变化（相对原貌）/);
    assert.match(await page.locator("#mask-description").textContent(),/仅整体填谷/);
    const scope = await page.locator("#local-mask-description").textContent();
    assert.match(scope,/半径 450 \/ 450 m/);
    assert.match(scope, name.startsWith("visible") ? /8\.000 km/ : /3\.952 km/);
    assert.match(scope, name === "hidden_dig" ? /−718|-718/ : name.includes("718") ? /\+718/ : /\+250/);
    await page.evaluate(() => {
      window.changedRGB=readRGB();const capture=captureCheckedDepth();
      window.changedDepth=capture.pixels;window.changedDepthDraws=capture.draws;
    });
    await screenshot(name);
    await page.locator("#hold-original").focus(); await page.keyboard.down("Space"); await settle();
    assert.equal(await page.locator("#hold-original").getAttribute("aria-pressed"),"true");
    assert.equal(await page.locator("#local-case").isDisabled(),true);
    const comparison = await page.evaluate(() => {
      const baselineDepth = captureCheckedDepth();
      const rgb = diff(changedRGB,readRGB()), depth = diff(changedDepth,baselineDepth.pixels);
      const fixed = {position:experiment.camera.position.toArray(),quaternion:experiment.camera.quaternion.toArray(),projection:experiment.camera.projectionMatrix.toArray()};
      return {rgb,depth,depthDraws:{changed:changedDepthDraws,baseline:baselineDepth.draws},fixed,amount:experiment.amount,metrics:document.querySelector("#local-metrics").textContent};
    });
    if (name === "hidden_dig") await screenshot("local-original");
    assert.equal(comparison.amount,0);
    assert.deepEqual(comparison.fixed,await page.evaluate(() => fixedCamera));
    assert.equal(comparison.depth.pixels === 0,name.startsWith("hidden"),name+" direct geometry");
    assert.equal(comparison.rgb.pixels === 0,name.startsWith("hidden"),name+" diagnostic RGB");
    assert.equal(reference.raster[`${name}_1x`].depthChangedOver1mm === 0,comparison.depth.pixels === 0,"independent depth classification");
    await page.keyboard.up("Space"); await settle();
    assert.equal(await page.evaluate(() => diff(changedRGB,readRGB()).pixels),0,"hold release is pixel exact");
    const values = await page.evaluate(() => {
      const t=experiment.terrain,pts=t.section(1),m=experiment.model;
      let area=0;
      const gap=p=>m.eye+(m.peak[1]-m.eye)*p.d/m.dist-p.y;
      for(let i=1;i<pts.length;i++){const a=gap(pts[i-1]),b=gap(pts[i]),dx=pts[i].d-pts[i-1].d;area+=Math.min(a,b)>=0?(a+b)*dx/2:Math.max(a,b)>0?Math.max(a,b)**2*dx/(2*Math.abs(a-b)):0;}
      return {minimum:t.minimum(pts).filled,relief:m.meta.summit.height-t.minimum(pts).filled,area};
    });
    assert.ok(Math.abs(values.relief-reference.cases[name].peakValleyRelief)<.002);
    assert.ok(Math.abs(values.area-reference.cases[name].areaBelowEyeSummitLine)<.1);
    // Audit the current smooth-normal/shadow renderer separately; do not impose
    // RGB equality on a lighting mechanism excluded by the geometry proof.
    await page.evaluate(() => experiment.setDiagnostic(false)); await settle();
    await page.evaluate(() => {window.shaded=readRGB();});
    await page.keyboard.down("Space"); await settle();
    const shadedRGB = await page.evaluate(() => diff(shaded,readRGB()));
    await page.keyboard.up("Space");
    await page.evaluate(() => experiment.setDiagnostic(true)); await settle();
    records.push({name,...comparison,values,shadedRGB});
    fs.writeFileSync(path.join(out,"pixel-comparisons.json"),JSON.stringify(records,null,2)+"\n");
    // Selection, keyboard movement and first-hit reverse selection stay coherent.
    await page.locator("#profile").focus(); await page.keyboard.press("ArrowRight");
    const selected = await page.evaluate(() => experiment.sight);
    assert.ok(selected.target.d>0);
    await page.locator("#sight-marker").click();
    assert.ok(Math.abs(await page.evaluate(() => experiment.sight.target.d)-selected.hit.d)<.001);
  }
  await page.locator("#mode-overall").click();
  assert.equal(await page.locator("#fill").inputValue(),"50");
  await page.locator("#mode-local").click();
  await page.locator("#reset").click(); await settle();
  assert.equal(await page.evaluate(() => experiment.mode),"overall");
  assert.equal(await page.evaluate(() => experiment.localName),"hidden_dig");
  assert.equal(await page.evaluate(() => diff(originalRGB,readRGB()).pixels),0,"reset restores opening pixels");
  // Minor: the explanation names valley arithmetic explicitly when selection moves.
  await page.evaluate(() => {experiment.setFill(99.96);experiment.select(experiment.originalValley.d+.99);});
  const rounding = await page.evaluate(() => ({explanation:document.querySelector("#explanation").textContent,arithmetic:document.querySelector("#arithmetic-detail").textContent,status:document.querySelector("#selection-status").textContent}));
  assert.match(rounding.explanation,/原谷底位置取整敏感.*三种读数随当前选点变化.*点击“原谷底位置”/);
  assert.match(rounding.arithmetic,/理想计算：通视.*分步乘加：通视.*融合乘加：通视/);
  assert.doesNotMatch(rounding.status,/取整敏感/);
  await screenshot("rounding-neighbour");
  for (const width of [1440,768,390,360,320]) {
    await page.setViewportSize({width,height:width===1440?900:844});
    await page.evaluate(() => experiment.setMode("local","visible_raise")); await settle();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth));
    if(width===1440) assert.ok(await page.locator("#profile").evaluate(el=>el.getBoundingClientRect().bottom<=innerHeight));
    await screenshot(`local-width-${width}`);
    // Hover and focus, including the below-frame valley direction and an in-frame ray.
    for (const d of [3952.296141497731,8000]) {
      await page.evaluate(d => experiment.select(d),d);
      await page.locator("#sight-marker").scrollIntoViewIfNeeded();
      for(const event of ["focus","hover"]) {
        if(event==="focus") { await page.keyboard.press("Tab"); await page.locator("#sight-marker").focus(); } else await page.locator("#sight-marker").hover();
        const bounds=await page.locator("#sight-marker-text").evaluate(el=>{const r=el.getBoundingClientRect(),p=document.querySelector(".scene").getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,parent:p.toJSON()};});
        if(width<=390) {
          assert.ok(bounds.left>=bounds.parent.left && bounds.right<=bounds.parent.right,`tooltip horizontal ${width}: ${JSON.stringify(bounds)}`);
          assert.ok(bounds.top>=bounds.parent.top && bounds.bottom<=bounds.parent.bottom,`tooltip vertical ${width}`);
        }
        responsive.push({width,d,event,...bounds});
      }
    }
    if(width<=390) await screenshot(`tooltip-${width}`);
  }
  assert.deepEqual(errors,[]);
  const report={browser:await browser.version(),mode:dev?"dev":"production",viewport:[1366,768],legacyDepthRejection,half,records,rounding,responsive,errors,
    rule:"Local group uses fixed per-face direct lighting; no cast shadows, fog or smooth-normal propagation. Crops are actual 3x readbacks, fixed per position group, same baseline/change. Shaded RGB is reported separately. Depth is packed WebGL depth, classification cross-checked with independent CPU evidence; not a human visibility threshold."};
  fs.writeFileSync(path.join(out,"local-verification.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify({out,browser:report.browser,mode:report.mode,records:records.map(({name,rgb,depth,shadedRGB})=>({name,rgb,depth,shadedRGB})),errors},null,2));
} finally {
  if(browser) await browser.close();
  if(server) { if(dev) await server.close(); else {server.httpServer.closeAllConnections();await new Promise(r=>server.httpServer.close(r));} }
}
