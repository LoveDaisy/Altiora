// Real Chromium smoke/regression check against the production build.
// npm run build && npm run verify-browser -- --out <evidence-dir>
import { chromium } from "playwright-core";
import { createServer } from 'vite';
import { preview } from './static-server.mjs';
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import assert from "node:assert/strict";
const flag = process.argv.indexOf("--out");
const out =
  flag >= 0
    ? path.resolve(process.argv[flag + 1])
    : fs.mkdtempSync(path.join(os.tmpdir(), "altiora-verify-"));
fs.mkdirSync(out, { recursive: true });
const chrome =
  process.env.CHROME ||
  [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].find(fs.existsSync);
if (!chrome)
  throw Error("Set CHROME to an installed Chromium/Chrome executable.");
let server, browser;
const errors = [];
try {
  server = process.argv.includes("--dev") ? await createServer({
    server: { host: "127.0.0.1", port: 0, open: false }, logLevel: "silent",
  }) : await preview({
    preview: { host: "127.0.0.1", port: 0, open: false },
    logLevel: "silent",
  });
  if (process.argv.includes("--dev")) await server.listen();
  const url = `http://127.0.0.1:${server.httpServer.address().port}`;
  browser = await chromium.launch({
    executablePath: chrome,
    headless: true,
    args: ["--enable-unsafe-swiftshader"],
  });
  const page = await browser.newPage({
    viewport: { width: 1366, height: 768 },
    deviceScaleFactor: 1,
  });
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  page.on("response", (r) => {
    if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`);
  });
  const externalRequests = [];
  await page.route("**/*", (route) => {
    if (new URL(route.request().url()).origin !== url) {
      externalRequests.push(route.request().url());
      return route.abort();
    }
    return route.continue();
  });
  await page.goto(url);
  await page.waitForFunction(() => !!window.experiment);
  await page.evaluate(() => document.fonts.ready);
  const baseline = await page.evaluate(async () => {
    await new Promise((r) =>
      requestAnimationFrame(() => requestAnimationFrame(r)),
    );
    const e = experiment,
      gl = e.renderer.getContext();
    const a = new Uint8Array(
      gl.drawingBufferWidth * gl.drawingBufferHeight * 4,
    );
    gl.readPixels(
      0,
      0,
      gl.drawingBufferWidth,
      gl.drawingBufferHeight,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      a,
    );
    window._baseline = a;
    return e.snapshot();
  });
  const independent = JSON.parse(
    fs.readFileSync(
      new URL("../docs/evidence/independent-geometry.json", import.meta.url),
    ),
  );
  assert.ok(Math.abs(baseline.peak[0] - independent.projected_x_ndc) < 0.002);
  assert.ok(Math.abs(baseline.peak[1] - independent.projected_y_ndc) < 0.002);
  await page.screenshot({
    path: path.join(out, "original.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  await page.locator("#fill").focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator("#fill").inputValue(), "0.01");
  const markerProjections = [];
  for (const value of [25, 50, 75, 99, 99.9, 99.96, 99.97]) {
    await page.locator("#fill").evaluate((el, v) => {
      el.value = v;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }, value);
    assert.equal(await page.locator("#fill-value").textContent(), `${value}%`);
    const snap = await page.evaluate(() => experiment.snapshot());
    assert.deepEqual(snap.position, baseline.position);
    assert.deepEqual(snap.quaternion, baseline.quaternion);
    assert.deepEqual(snap.peak, baseline.peak);
    assert.equal(snap.fov, baseline.fov);
    const marker = await page.evaluate(() => {
      const angle = experiment.sight.target.angle,
        h = document.querySelector("#viewport").clientHeight;
      const ndcY =
        Math.tan(((angle - 2) * Math.PI) / 180) /
        Math.tan((19 * Math.PI) / 180);
      return {
        inFrame: Math.abs(ndcY) <= 1,
        expected: ((1 - ndcY) * h) / 2,
        actual: parseFloat(document.querySelector("#sight-marker").style.top),
        outside: document
          .querySelector("#sight-marker")
          .classList.contains("outside"),
      };
    });
    markerProjections.push({ fillPercent: value, ...marker });
    if (marker.inFrame)
      assert.ok(
        Math.abs(marker.actual - marker.expected) < 0.001,
        `in-frame direction is never clamped away from its projected ray: ${JSON.stringify(marker)}`,
      );
    else assert.ok(marker.outside);

    if (value === 99.96) {
      assert.equal(snap.sight.roundingSensitive, true);
      for (const id of [
        "selection-status",
        "selection-detail",
        "explanation",
        "sight-marker-text",
      ])
        assert.match(
          await page.locator(`#${id}`).textContent(),
          /取整|Float32/,
        );
      const classification = await page.evaluate(() => ({
        ideal: experiment.sight.visible,
        alternatives: experiment.sight.alternatives.map(p => [p.arithmetic,p.visible]),
        text: document.querySelector("#arithmetic-detail").textContent,
      }));
      assert.equal(classification.ideal, true);
      assert.deepEqual(classification.alternatives, [["separate",false],["fused",true]]);
      assert.match(classification.text, /理想计算：通视.*Float32 分步乘加：被挡.*Float32 融合乘加：通视/);
      await page.locator("#calculation summary").click();
      await page.screenshot({
        path: path.join(out, "rounding-sensitive.jpg"),
        type: "jpeg",
        quality: 82,
        fullPage: true,
      });
    }
    if (value === 99.96) {
      const identity = await page.evaluate(() => {
        const e = experiment, records = [];
        for (const d of [e.originalValley.d, e.originalValley.d + .99, e.model.dist - .99, e.model.dist]) {
          e.select(d);
          records.push({ d, title: document.querySelector("#selection-title").textContent,
            status: document.querySelector("#selection-status").textContent,
            arithmetic: document.querySelector("#arithmetic-detail").textContent,
            visible: e.sight.visible, alternatives: e.sight.alternatives.map(p => [p.arithmetic,p.visible]) });
        }
        e.select(e.originalValley.d);
        return records;
      });
      assert.match(identity[0].title, /原谷底/);
      assert.equal(identity[1].title, "所选坡面");
      assert.equal(identity[2].title, "所选坡面");
      assert.equal(identity[3].title, "模型峰顶");
      assert.equal(identity[1].visible, true);
      assert.deepEqual(identity[1].alternatives, [["separate",true],["fused",true]]);
      assert.notEqual(identity[0].status, identity[1].status);
      fs.writeFileSync(path.join(out,"point-identity.json"), JSON.stringify(identity,null,2)+"\n");
      await page.locator("#calculation summary").click();
    }
    if (value === 50)
      await page.screenshot({
        path: path.join(out, "half-filled.jpg"),
        type: "jpeg",
        quality: 82,
        fullPage: true,
      });
  }
  await page.locator("#pick-valley").click();
  await page.locator("#near-full").click();
  const valley99 = await page.evaluate(() => experiment.sight);
  assert.equal(valley99.visible, false);
  assert.ok(Math.abs(valley99.blocker.d - 2540) < 2);
  await page.screenshot({
    path: path.join(out, "near-filled.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  const rayProjection = await page.evaluate(() => {
    const e = experiment,
      p = e.sight.target.pos,
      h = e.sight.hit.pos;
    // A projection matrix acts on homogeneous coordinates; camera basis is fixed.
    const v = e.camera.matrixWorldInverse.elements,
      q = e.camera.projectionMatrix.elements;
    const project = (p) => {
      const y = v[1] * p[0] + v[5] * p[1] + v[9] * p[2] + v[13],
        z = v[2] * p[0] + v[6] * p[1] + v[10] * p[2] + v[14];
      return (q[5] * y) / -z;
    };
    return Math.abs(project(p) - project(h));
  });
  assert.ok(rayProjection < 1e-9, "target and first hit share image ray");
  await page.locator("#sight-marker").click();
  assert.ok(
    Math.abs(
      (await page.evaluate(() => experiment.sight.target.d)) - valley99.hit.d,
    ) < 0.001,
  );
  const scenePickBox = await page.locator("#scene-pick").boundingBox();
  await page.locator("#scene-pick").click({ position: { x: 12, y: scenePickBox.height * 0.72 } });
  assert.ok(
    await page.evaluate(() => experiment.sight.visible),
    "scene centreline selects visible surface",
  );
  await page.screenshot({
    path: path.join(out, "scene-selection.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  await page.locator("#pick-valley").click();
  await page.locator("#pick-blocker").click();
  assert.ok(
    Math.abs((await page.evaluate(() => experiment.sight.target.d)) - 2540) < 2,
  );
  await page.screenshot({
    path: path.join(out, "limiting-fold.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  await page.locator("#pick-peak").click();
  const summit = await page.evaluate(() => experiment.sight);
  assert.equal(summit.visible, false);
  assert.match(await page.locator("#peak-h").textContent(), /被近脊遮挡/);
  await page.screenshot({
    path: path.join(out, "peak-direction.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  // Free pointer selection and keyboard distance selection use the same ray.
  const box = await page.locator("#profile").boundingBox();
  await page.mouse.click(box.x + box.width * 0.55, box.y + box.height * 0.5);
  const beforeKey = await page.evaluate(() => experiment.sight.target.d);
  await page.locator("#profile").focus();
  await page.keyboard.press("ArrowRight");
  assert.ok(
    Math.abs(
      (await page.evaluate(() => experiment.sight.target.d)) - beforeKey - 100,
    ) < 0.001,
  );
  await page.locator("#pick-valley").click();
  await page.locator("#fill").focus();
  await page.keyboard.press("End");
  assert.equal(await page.locator("#fill").inputValue(), "100");
  const comparison = await page.evaluate(async () => {
    await new Promise((r) =>
      requestAnimationFrame(() => requestAnimationFrame(r)),
    );
    const e = experiment,
      gl = e.renderer.getContext(),
      w = gl.drawingBufferWidth,
      h = gl.drawingBufferHeight,
      b = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, b);
    let changed = 0,
      upperChanged = 0;
    for (let i = 0; i < b.length; i += 4) {
      if (
        Math.max(
          Math.abs(b[i] - _baseline[i]),
          Math.abs(b[i + 1] - _baseline[i + 1]),
          Math.abs(b[i + 2] - _baseline[i + 2]),
        ) > 3
      ) {
        changed++;
        if (i / 4 >= (w * h) / 2) upperChanged++;
      }
    }
    return {
      width: w,
      height: h,
      threshold: "max RGB channel delta >3 (8-bit)",
      changed,
      total: w * h,
      changedPercent: (100 * changed) / (w * h),
      upperHalfChanged: upperChanged,
      snapshot: e.snapshot(),
      readouts: document.querySelector(".readouts").innerText,
    };
  });
  assert.deepEqual(comparison.snapshot.position, baseline.position);
  assert.deepEqual(comparison.snapshot.quaternion, baseline.quaternion);
  assert.deepEqual(comparison.snapshot.peak, baseline.peak);
  assert.ok(comparison.changed > 0);
  assert.equal(comparison.upperHalfChanged, 0);
  await page.screenshot({
    path: path.join(out, "filled.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  const holdBox = await page.locator("#hold-original").boundingBox();
  await page.mouse.move(holdBox.x + 10, holdBox.y + 10);
  await page.mouse.down();
  assert.equal(await page.evaluate(() => experiment.amount), 0);
  await page.mouse.move(holdBox.x - 30, holdBox.y + 60);
  await page.mouse.up();
  assert.equal(await page.evaluate(() => experiment.amount), 1);
  await page.locator("#hold-original").focus();
  await page.keyboard.down("Space");
  assert.equal(await page.evaluate(() => experiment.amount), 0);
  await page.keyboard.up("Space");
  assert.equal(await page.evaluate(() => experiment.amount), 1);
  await page.locator("#enlarge").click();
  assert.equal(await page.locator("#enlarge").getAttribute("aria-pressed"), "true");
  await page.screenshot({ path: path.join(out,"expanded.jpg"), type:"jpeg", quality:82 });
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#enlarge").getAttribute("aria-pressed"), "false");
  assert.equal(await page.evaluate(() => document.querySelector(".workbench").inert), false);
  await page.locator("#highlight").check();
  await page.screenshot({
    path: path.join(out, "visible-fill.jpg"),
    type: "jpeg",
    quality: 82,
    fullPage: true,
  });
  await page.locator("#highlight").uncheck();
  await page.locator("#reset").click();
  assert.equal(await page.locator("#fill").inputValue(), "0");
  const reset = await page.evaluate(async () => {
    await new Promise((r) =>
      requestAnimationFrame(() => requestAnimationFrame(r)),
    );
    const e = experiment,
      gl = e.renderer.getContext(),
      b = new Uint8Array(_baseline.length);
    gl.readPixels(
      0,
      0,
      gl.drawingBufferWidth,
      gl.drawingBufferHeight,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      b,
    );
    return b.every((v, i) => v === _baseline[i]);
  });
  assert.ok(reset, "reset pixel-exact");
  await page.locator("#pick-valley").click();
  const beforeSky = await page.evaluate(() => experiment.sight);
  const statusBeforeSky = await page.locator("#selection-status").textContent();
  await page.locator("#scene-pick").click({ position: { x: 12, y: 1 } });
  assert.match(
    await page.locator("#scene-message").textContent(),
    /无地面落点.*保留上次/,
  );
  assert.equal(
    await page.locator("#selection-status").textContent(),
    statusBeforeSky,
  );
  assert.deepEqual(await page.evaluate(() => experiment.sight), beforeSky);
  const widths = [];
  for (const [width, height] of [
    [1366, 768],
    [1440, 900],
    [1920, 1080],
    [1280, 800],
    [768, 900],
    [390, 844],
    [320, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    const state = await page.evaluate(() => ({
      client: document.documentElement.clientWidth,
      scroll: document.documentElement.scrollWidth,
      slider: document.querySelector("#fill").getBoundingClientRect().toJSON(),
      peak: experiment.snapshot().peak,
      profile: document
        .querySelector("#profile")
        .getBoundingClientRect()
        .toJSON(),
      scene: document.querySelector(".scene").getBoundingClientRect().toJSON(),
      controls: document
        .querySelector(".pick-row")
        .getBoundingClientRect()
        .toJSON(),
    }));
    assert.ok(state.scroll <= state.client + 1);
    if (width >= 1280) {
      assert.ok(
        state.profile.bottom <= height,
        `full profile fits ${width}x${height}`,
      );
      assert.ok(state.slider.bottom <= height);
    }
    if (width === 390) {
      await page.locator("#pick-valley").click();
      await page.locator("#near-full").click();
      await page.locator("#profile").click({ position: { x: 120, y: 45 } });
      assert.ok((await page.evaluate(() => experiment.sight.target.d)) > 0);
      await page.locator("#reset").click();
    }
    if (width === 320) {
      await page.locator("#profile").scrollIntoViewIfNeeded();
      for (const which of ["valley", "peak"]) {
        const point = await page.evaluate((which) => {
          const svg = document.querySelector("#profile"),
            W = svg.viewBox.baseVal.width;
          const d =
            which === "valley"
              ? experiment.originalValley.d
              : experiment.model.dist;
          const p = new DOMPoint(
            44 + (d / experiment.model.dist) * (W - 60),
            80,
          ).matrixTransform(svg.getScreenCTM());
          return { x: p.x, y: p.y, d };
        }, which);
        await page.mouse.click(point.x, point.y);
        assert.ok(
          Math.abs(
            (await page.evaluate(() => experiment.sight.target.d)) - point.d,
          ) < 0.001,
          "320px known distance via SVG screen transform",
        );
      }
      await page.locator("#reset").click();
    }
    widths.push({ width, height, ...state });
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: path.join(out, `width-${width}.jpg`),
      type: "jpeg",
      quality: 80,
      fullPage: true,
    });
  }
  await page.locator("#notes summary").click();
  assert.equal(await page.locator("#notes").getAttribute("open"), "");
  const method = await page.request.get(url + "/method.html");
  assert.equal(method.status(), 200);
  assert.match(await method.text(), /Copernicus/);
  assert.deepEqual(errors, []);
  assert.deepEqual(externalRequests, []);
  // Keep compact evidence; exact mesh cuts are reproducible from the grid.
  const compact = (s) => ({
    amount: s.amount,
    position: s.position,
    quaternion: s.quaternion,
    fov: s.fov,
    peak: s.peak,
  });
  comparison.snapshot = compact(comparison.snapshot);
  const report = {
    browser: await browser.version(),
    platform: process.platform,
    mode: process.argv.includes("--dev") ? "dev" : "production",
    viewport: [1366, 768],
    deviceScaleFactor: 1,
    baseline: compact(baseline),
    comparison,
    pixelExactReset: reset,
    responsive: widths,
    consoleErrors: errors,
    valley99,
    summit,
    targetHitProjectionDifferenceNDC: rayProjection,
    markerProjections,
    externalRequests,
    checks: [
      "projection agrees with independent WGS84 pinhole within 0.002 NDC",
      "native slider ArrowRight/End",
      "25/50/75 continuous states",
      "camera and peak invariant",
      "upper half unchanged",
      "visible fill diagnostic",
      "pixel-exact reset",
      "7 viewports without horizontal overflow; full scene/control/profile fit 1366x768,1440x900,1280x800,1920x1080",
      "pointer and keyboard section selection; scene centreline and first-hit reverse selection; valley/fold/peak presets; narrow-screen selection",
      "99% valley occluded, summit direction explicitly labelled occluded",
      "in-frame direction overlay agrees with ray projection within 0.001 CSS px serialization tolerance",
      "offline runtime: all non-localhost requests blocked, none attempted",
      "99.96% rounding-sensitive labels in readouts, marker and valley conclusion",
      "320px SVG valley/peak click distances; sky no-hit retains coherent selection",
      "hold-original pointer capture/outside release and keyboard restore; independent expanded view Escape restores controls",
      "exact valley/peak identity and +0.99m/-0.99m ordinary slopes at 99.96%; three actual arithmetic results",
      "method link 200",
    ],
  };
  fs.writeFileSync(
    path.join(out, "browser-verification.json"),
    JSON.stringify(report, null, 2) + "\n",
  );
  console.log(JSON.stringify(report, null, 2));
} finally {
  if (browser) await browser.close();
  console.log("Browser closed.");
  if (server) {
    if (process.argv.includes("--dev")) await server.close();
    else {
      server.httpServer.closeAllConnections();
      await new Promise((r) => server.httpServer.close(r));
    }
  }
}
