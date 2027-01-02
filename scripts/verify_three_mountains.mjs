// npm run build && node scripts/verify_three_mountains.mjs --out /absolute/external/evidence
// Existing per-scene verifiers carry the full scientific and interaction regressions.
import { chromium } from 'playwright-core';
import { preview } from './static-server.mjs';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';

const i = process.argv.indexOf('--out');
const out = i < 0 ? fs.mkdtempSync(path.join(os.tmpdir(), 'altiora-three-')) : path.resolve(process.argv[i + 1]);
fs.mkdirSync(out, { recursive: true });
const chrome = process.env.CHROME || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(fs.existsSync);
assert.ok(chrome, 'Set CHROME to a Chromium executable');
const pages = [
  { id: 'meili', route: '/', scene: '.scene', control: '#fill', method: '#notes' },
  { id: 'gongga', route: '/gongga.html', scene: '#view', control: '#station', method: '#method-title' },
  { id: 'namcha', route: '/namcha.html', scene: '#track-stage', control: '#track-distance', method: '#method' },
  { id: 'namcha-eyes', route: '/namcha.html?mode=eyes', navRoute: '/namcha.html', scene: '#stage', control: '#stations', method: '#method' },
];
const errors = [], external = [], layouts = [], navigation = [], wall = [], shortScreens = [], counterexampleReturns = [], portraitKeyboard = [], shortMethodReturns = [];
const modeSwitches = [], touchModeSwitches = [], namchaModes = [];
let server, browser;
const settle = page => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
const ready = (page, id) => page.waitForFunction(id => {
  if (id === 'meili') return !!window.experiment;
  if (id === 'gongga') return !!window.gongga?.snapshot();
  if (id === 'namcha-eyes') return document.body.dataset.namchaMode === 'eyes' && !!window.namcha?.ready;
  const s = window.namchaParallax?.snapshot();
  return document.body.dataset.namchaMode === 'parallax' && s?.enabled && s.ready && !s.pending && !s.error;
}, id);
async function state(page, id) {
  return page.evaluate(id => id === 'meili' ? [experiment.mode, experiment.amount] : id === 'gongga' ? gongga.snapshot().offset : id === 'namcha' ? [document.body.dataset.namchaMode, namchaParallax.snapshot().displayed.id, namchaParallax.snapshot().pathIndex] : [document.body.dataset.namchaMode, namcha.snapshot().id, namcha.snapshot().mode], id);
}
// Measure actual hit targets; a box inside the viewport can still be occluded.
async function centerHit(page, selector, scroll = true) {
  if (scroll) await page.locator(selector).evaluate(e => e.scrollIntoView({ block: 'center' }));
  await settle(page);
  return page.locator(selector).evaluate(e => {
    const r = e.getBoundingClientRect(), hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    const style = getComputedStyle(e), ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
    return { selector: e.id || e.dataset.wallQ || e.dataset.id || e.tagName, box: r.toJSON(), hit: hit?.id || hit?.tagName,
      reachable: r.top >= 0 && r.bottom <= innerHeight && (hit === e || e.contains(hit)),
      focused: document.activeElement === e, focusVisible: e.matches(':focus-visible'), outline: style.outlineWidth,
      focusRingVisible: r.top >= ring && r.bottom + ring <= innerHeight && r.left >= ring && r.right + ring <= innerWidth };
  });
}
try {
  server = await preview({ preview: { host: '127.0.0.1', port: 0 }, logLevel: 'silent' });
  const origin = `http://127.0.0.1:${server.httpServer.address().port}`;
  browser = await chromium.launch({ executablePath: chrome, headless: true, args: ['--enable-unsafe-swiftshader'] });
  async function context(viewport) {
    const context = await browser.newContext({ viewport, deviceScaleFactor: 1, hasTouch: true, isMobile: viewport.width < 600 });
    await context.route('**/*', r => {
      if (new URL(r.request().url()).origin !== origin) { external.push(r.request().url()); return r.abort(); }
      return r.continue();
    });
    context.on('page', page => {
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
      page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`); });
    });
    return context;
  }
  for (const viewport of [{ width: 1366, height: 768 }, { width: 768, height: 1024 }, { width: 390, height: 844 }, { width: 320, height: 740 }]) {
    const ctx = await context(viewport), page = await ctx.newPage();
    for (const spec of pages) {
      await page.goto(origin + spec.route); await ready(page, spec.id); await settle(page);
      assert.equal(await page.locator('.site-brand').textContent(), 'Altiora · 寻找高山');
      assert.equal(await page.locator('.site-header nav a').count(), 3);
      assert.equal(await page.locator('.site-header [aria-current="page"]').getAttribute('href'), spec.navRoute ?? spec.route);
      if (spec.id === 'namcha') {
        assert.equal(await page.evaluate(() => namcha.ready), false, 'default parallax does not initialize legacy data');
        await page.locator('#track-next').tap();
        await page.waitForFunction(() => namchaParallax.snapshot().displayed?.id === 's01' && !namchaParallax.snapshot().pending);
        namchaModes.push({ viewport, entry: '/namcha.html', displayed: 's01', legacyUninitialized: true });
      }
      const boxes = await page.evaluate(({ scene, control }) => {
        const rect = selector => document.querySelector(selector).getBoundingClientRect().toJSON();
        return { scene: rect(scene), control: rect(control), header: rect('.site-header'), title: rect('h1'), overflow: document.documentElement.scrollWidth > innerWidth };
      }, spec);
      assert.equal(boxes.overflow, false);
      assert.ok(boxes.scene.top >= boxes.title.bottom && boxes.scene.bottom <= viewport.height, JSON.stringify(boxes));
      assert.ok(boxes.control.top >= 0 && boxes.control.bottom <= viewport.height, JSON.stringify(boxes));
      // Keyboard order: brand, each mountain in visual order, Wonderloom return, then methods.
      await page.locator('.site-brand').focus();
      for (const href of ['/', '/gongga.html', '/namcha.html', 'https://wonderloom.space/projects/altiora/', spec.method]) {
        await page.keyboard.press('Tab');
        assert.equal(await page.evaluate(() => document.activeElement.getAttribute('href')), href);
      }
      // Follow the actual keyboard-focused method entry; return preserves experiment state.
      const before = await state(page, spec.id);
      await page.keyboard.press('Enter');
      assert.equal(await page.evaluate(selector => document.activeElement === document.querySelector(selector), spec.method), true);
      if (spec.id === 'meili') assert.equal(await page.locator('#notes').getAttribute('open'), '');
      assert.ok(await page.locator(spec.method).isVisible());
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      if (spec.id === 'namcha-eyes') {
        await settle(page);
        const profile = await page.locator('#profile').evaluate(svg => {
          const box = svg.getBoundingClientRect();
          return { width: box.width, viewWidth: svg.viewBox.baseVal.width,
            text: [...svg.querySelectorAll('text')].map(e => ({ left: e.getBoundingClientRect().left - box.left, right: e.getBoundingClientRect().right - box.left, size: parseFloat(getComputedStyle(e).fontSize) })) };
        });
        assert.ok(Math.abs(profile.width - profile.viewWidth) < .1);
        assert.ok(profile.text.every(t => t.left >= 0 && t.right <= profile.width && t.size >= 11), JSON.stringify(profile));
      }
      await page.locator('[data-return-scene]').click();
      assert.equal(await page.evaluate(() => scrollY), 0);
      assert.deepEqual(await state(page, spec.id), before);
      assert.equal(await page.evaluate(() => document.activeElement.matches('button, input')), true);
      layouts.push({ id: spec.id, viewport, ...boxes, methodReturnPreserved: before });
      if (viewport.width === 1366 || (viewport.width === 390 && spec.id === 'meili')) {
        await page.locator('.site-brand').focus(); await page.locator('.site-brand').blur();
        await page.screenshot({ path: path.join(out, `${spec.id}-${viewport.width}.jpg`), type: 'jpeg', quality: 86 });
      }
      // Real links work from every entry, including a keyboard-activated next station.
      if (spec.id === 'namcha') {
        await page.locator('#mode-eyes').click(); await ready(page, 'namcha-eyes');
        await page.locator('#stations [data-id="max_stencil"]').tap();
        assert.equal(await page.evaluate(() => namcha.snapshot().id), 'max_stencil');
        await page.locator('#mode-parallax').click(); await ready(page, 'namcha');
        assert.deepEqual(await state(page, spec.id), before);
        namchaModes.at(-1).sixEyesRoundtrip = 'max_stencil';
        namchaModes.at(-1).parallaxStateRetained = before;
      }
      const next = spec.id === 'namcha' ? pages[0] : pages[(pages.indexOf(spec) + 1) % pages.length];
      await page.locator(`.site-header nav a[href="${next.navRoute ?? next.route}"]`).focus();
      await Promise.all([page.waitForEvent('domcontentloaded'), page.keyboard.press('Enter')]);
      await page.waitForURL(url => url.pathname === (next.navRoute ?? next.route));
      if (next.id === 'namcha-eyes') {
        await ready(page, 'namcha');
        await page.locator('#mode-eyes').click();
      }
      await ready(page, next.id);
      navigation.push({ from: spec.id, to: next.id, viewport, explicitEyesSwitch: next.id === 'namcha-eyes' });
    }
    await ctx.close();
  }

  // The q correction is tested against actual projected roots, including broad gaps.
  const ctx = await context({ width: 1366, height: 768 }), page = await ctx.newPage();
  await page.goto(origin); await ready(page, 'meili'); await page.locator('#mode-wall').click();
  assert.match(await page.locator('#wall-level-help').textContent(), /抬高量线.*八档非等距/s);
    assert.match(await page.locator('#wall-details').textContent(), /量线仰角.*中心天际线仰角.*八档/s);
  await page.locator('#wall-details summary').click();
  for (const [name, index, expectedWidth] of [['real', 2, .872996], ['real', 3, 3.657606], ['wall', 5, .001349]]) {
    await page.locator(`[data-wall-case="${name}"]`).click();
    await page.locator('#wall-level').fill(String(index)); await settle(page);
    const record = await page.evaluate(() => {
      const s = experiment.wall, rec = s.intervalsDegrees;
      const saddle = Number(document.querySelector('#wall-overlay circle').getAttribute('cx'));
      const gap = rec.slice(1).map((p, i) => [rec[i][1], p[0]]).find(([a, b]) => {
        const x1 = experiment.projectWall(a, s.elevationDegrees)[0], x2 = experiment.projectWall(b, s.elevationDegrees)[0];
        return Math.min(x1, x2) < saddle && saddle < Math.max(x1, x2);
      });
      const pixels = Math.abs(experiment.projectWall(gap[1], s.elevationDegrees)[0] - experiment.projectWall(gap[0], s.elevationDegrees)[0]);
      return { name: s.name, q: s.q, gapDegrees: gap[1] - gap[0], pixels, note: document.querySelector('#wall-zoom-note').textContent };
    });
    assert.ok(Math.abs(record.gapDegrees - expectedWidth) < 1e-6);
    assert.match(record.note, record.pixels < 1 ? /小于一像素/ : /已超过一像素/);
    if (record.pixels >= 1) assert.doesNotMatch(record.note, /小于一像素/);
    wall.push(record);
  }
  await page.locator('[data-wall-case="real"]').click();
  for (const [index, expected] of [[0, /尚未在此鞍部形成断口/], [7, /已越过此鞍部.*一侧已无过线段/]]) {
    await page.locator('#wall-level').fill(String(index)); await settle(page);
    assert.match(await page.locator('#wall-zoom-note').textContent(), expected);
    if (index === 7) assert.equal(await page.evaluate(() => experiment.wall.intervalsDegrees.length), 1);
    wall.push({ name: 'real', q: await page.evaluate(() => experiment.wall.q), note: await page.locator('#wall-zoom-note').textContent() });
  }
  await page.locator('[data-wall-case="narrow"]').click();
  assert.equal(await page.locator('#wall-zoom').isVisible(), false);
  assert.equal(await page.locator('#wall-zoom').evaluate(e => e.getBoundingClientRect().height), 0);
  await page.setViewportSize({ width: 320, height: 568 });
  for (const height of [568, 740, 568]) {
    await page.setViewportSize({ width: 320, height }); await settle(page);
    assert.equal(await page.locator('#wall-zoom').evaluate(e => e.getBoundingClientRect().height), 0);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  }
  await page.locator('[data-wall-case="wall"]').click(); await page.locator('#wall-before').click();
  await page.locator('#wall-readout').scrollIntoViewIfNeeded(); await settle(page);
  const coVisible = await page.evaluate(() => ({ scene: document.querySelector('.scene').getBoundingClientRect().toJSON(), readout: document.querySelector('#wall-readout').getBoundingClientRect().toJSON() }));
  assert.ok(coVisible.scene.top >= 0 && coVisible.scene.bottom <= 568 && coVisible.readout.bottom <= 568, JSON.stringify(coVisible));
  await page.screenshot({ path: path.join(out, 'meili-wall-320.jpg'), type: 'jpeg', quality: 86 });
  await ctx.close();

  // Enter wall mode in portrait, rotate, then use actual touch targets. Scroll
  // each control/readout into view and verify it receives its own centre hit.
  for (const landscape of [{ width: 568, height: 320 }, { width: 640, height: 320 }, { width: 640, height: 360 }]) {
    const portrait = { width: landscape.height, height: landscape.width };
    console.log(`Checking portrait rotation to ${landscape.width}×${landscape.height}`);
    const rotated = await context(portrait), mobile = await rotated.newPage();
    await mobile.goto(origin); await ready(mobile, 'meili');
    await mobile.locator('#mode-wall').tap();
    await mobile.setViewportSize(landscape); await settle(mobile);
    const hits = [];
    async function reachable(selector) {
      const hit = await centerHit(mobile, selector);
      assert.equal(hit.reachable, true, JSON.stringify({ landscape, ...hit })); hits.push(hit);
    }
    const scene = await mobile.locator('.scene').boundingBox();
    assert.ok(Math.abs(scene.width / scene.height - 2) < .001);
    // Negative control reproduces the review failure using the former sticky
    // rule, proving the hit probe detects the canvas overlay.
    let formerlyOccluded;
    if (landscape.width === 568) {
      const oldRule = await mobile.addStyleTag({ content: '.explorer:not(.expanded) .mountain-column { position: sticky !important; }' });
      formerlyOccluded = await centerHit(mobile, '#wall-before');
      assert.equal(formerlyOccluded.reachable, false);
      await oldRule.evaluate(e => e.remove());
    }
    await reachable('[data-wall-case="wall"]'); await mobile.locator('[data-wall-case="wall"]').tap();
    await reachable('#wall-level');
    const range = await mobile.locator('#wall-level').boundingBox();
    await mobile.locator('#wall-level').tap({ position: { x: range.width * .95, y: range.height / 2 } });
    assert.equal(await mobile.evaluate(() => experiment.wall.q), .95);
    await reachable('#wall-before'); await mobile.locator('#wall-before').tap();
    assert.equal(await mobile.evaluate(() => experiment.wall.q), .869);
    await reachable('#wall-after'); await mobile.locator('#wall-after').tap();
    assert.equal(await mobile.evaluate(() => experiment.wall.q), .871);
    await reachable('#wall-readout');
    await reachable('#mode-local'); await mobile.locator('#mode-local').tap();
    assert.equal(await mobile.evaluate(() => experiment.mode), 'local');
    await reachable('#mode-overall'); await mobile.locator('#mode-overall').tap();
    assert.equal(await mobile.evaluate(() => experiment.mode), 'overall');
    // Follow natural Tab order from methods to the fill slider, without
    // programmatic scrolling of the focused controls.
    await mobile.locator('.method-link').focus();
    const focus = [];
    for (let n = 0; n < 20; n++) {
      await mobile.keyboard.press('Tab'); await settle(mobile);
      const id = await mobile.evaluate(() => document.activeElement.id);
      if (await mobile.evaluate(() => !!document.activeElement.closest('.workbench'))) {
        const hit = await centerHit(mobile, `#${id}`, false);
        assert.ok(hit.reachable && hit.focused && hit.focusVisible && hit.focusRingVisible && parseFloat(hit.outline) > 0, JSON.stringify({ landscape, ...hit }));
        focus.push(hit);
      }
      if (id === 'fill') break;
    }
    assert.equal(focus.at(-1)?.selector, 'fill');
    await mobile.keyboard.press('End'); assert.equal(await mobile.evaluate(() => experiment.amount), 1);
    await mobile.screenshot({ path: path.join(out, `meili-focus-${landscape.width}-${landscape.height}.jpg`), type: 'jpeg', quality: 86 });
    await mobile.locator('#mode-wall').tap(); await reachable('#wall-readout');
    await mobile.screenshot({ path: path.join(out, `meili-wall-${landscape.width}-${landscape.height}.jpg`), type: 'jpeg', quality: 86 });
    await mobile.setViewportSize(portrait); await settle(mobile);
    await reachable('#wall-before'); await mobile.locator('#wall-before').tap();
    assert.equal(await mobile.evaluate(() => experiment.mode), 'wall');
    shortScreens.push({ portrait, landscape, wallAspect: scene.width / scene.height, formerlyOccluded, hits, focus, portraitReturn: true });
    await rotated.close();
  }

  // Native keyboard scrolling must work in both directions under the portrait
  // terrain, without a test helper scrolling any focused target into view.
  const portraitContext = await context({ width: 320, height: 568 });
  const keyboardPage = await portraitContext.newPage();
  await keyboardPage.goto(origin); await ready(keyboardPage, 'meili');
  for (const mode of ['overall', 'local', 'wall']) {
    await keyboardPage.locator(`#mode-${mode}`).tap();
    assert.equal(await keyboardPage.evaluate(() => experiment.mode), mode);
    await keyboardPage.locator('.method-link').focus();
    const records = [];
    async function recordFocus(direction) {
      const id = await keyboardPage.evaluate(() => document.activeElement.id);
      if (await keyboardPage.evaluate(() => !!document.activeElement.closest('.workbench'))) {
        const hit = await centerHit(keyboardPage, id ? `#${id}` : ":focus", false);
        assert.ok(hit.reachable && hit.focused && hit.focusVisible && hit.focusRingVisible, JSON.stringify({ mode, direction, ...hit }));
        records.push({ direction, ...hit });
      }
      return id;
    }
    let id;
    for (let n = 0; n < 30 && id !== 'hold-original'; n++) {
      await keyboardPage.keyboard.press('Tab'); id = await recordFocus('forward');
    }
    assert.equal(id, 'hold-original');
    for (let n = 0; n < 30 && id !== 'mode-overall'; n++) {
      await keyboardPage.keyboard.press('Shift+Tab'); id = await recordFocus('reverse');
    }
    assert.equal(id, 'mode-overall');
    assert.ok(records.some(r => r.direction === 'reverse' && r.selector === (mode === 'overall' ? 'fill' : mode === 'local' ? 'local-case' : 'wall-level')), JSON.stringify({mode, records}));
    await keyboardPage.screenshot({ path: path.join(out, `portrait-keyboard-${mode}.jpg`), type: 'jpeg', quality: 86 });
    portraitKeyboard.push({ mode, records });
  }
  // Pointer interaction keeps sticky co-comparison after keyboard use.
  await keyboardPage.locator('#wall-before').tap();
  await keyboardPage.locator('#wall-readout').scrollIntoViewIfNeeded(); await settle(keyboardPage);
  const touchComparison = await keyboardPage.evaluate(() => {
    const scene = document.querySelector('.scene').getBoundingClientRect();
    const readout = document.querySelector('#wall-readout').getBoundingClientRect();
    return { scene: scene.toJSON(), readout: readout.toJSON(), sticky: getComputedStyle(document.querySelector('.mountain-column')).position };
  });
  assert.equal(touchComparison.sticky, 'sticky');
  assert.ok(touchComparison.scene.top >= 0 && touchComparison.scene.bottom <= 568 && touchComparison.readout.bottom <= 568);
  await portraitContext.close();

  // A mode change can move the still-focused button without another focusin.
  // Use real keys from methods; no locator click/focus/scroll on the controls.
  for (const viewport of [{ width: 640, height: 320 }, { width: 568, height: 320 }, { width: 320, height: 568 }]) {
    const ctx = await context(viewport), page = await ctx.newPage();
    await page.goto(origin); await ready(page, 'meili');
    await page.locator('.method-link').focus();
    let id;
    for (let n = 0; n < 12 && id !== 'mode-wall'; n++) {
      await page.keyboard.press('Tab'); await settle(page);
      id = await page.evaluate(() => document.activeElement.id);
    }
    assert.equal(id, 'mode-wall');
    const order = ['overall', 'local', 'wall'];
    let current = 2;
    for (const mode of ['wall', 'local', 'overall', 'local', 'wall', 'overall']) {
      const target = order.indexOf(mode);
      while (current !== target) {
        await page.keyboard.press(current > target ? 'Shift+Tab' : 'Tab');
        current += current > target ? -1 : 1;
      }
      await settle(page);
      const before = await page.evaluate(() => scrollY);
      await page.keyboard.press('Enter'); await settle(page);
      assert.equal(await page.evaluate(() => experiment.mode), mode);
      const focus = await centerHit(page, `#mode-${mode}`, false);
      assert.ok(focus.reachable && focus.focused && focus.focusVisible && focus.focusRingVisible && parseFloat(focus.outline) > 0,
        JSON.stringify({ viewport, mode, focus }));
      // Re-selecting a visible mode must not introduce scroll jitter.
      const after = await page.evaluate(() => scrollY);
      await page.keyboard.press('Space'); await settle(page);
      assert.equal(await page.evaluate(() => scrollY), after);
      await page.keyboard.press('Tab'); await settle(page);
      const nextTab = mode === 'wall' ? '[data-wall-case="real"]' : mode === 'local' ? '#mode-wall' : '#mode-local';
      assert.equal(await page.evaluate(sel => document.activeElement === document.querySelector(sel), nextTab), true);
      const nextFocus = await centerHit(page, nextTab, false);
      assert.ok(nextFocus.reachable && nextFocus.focused && nextFocus.focusVisible && nextFocus.focusRingVisible, JSON.stringify(nextFocus));
      modeSwitches.push({ viewport, mode, before, after, focus, nextTab, nextFocus });
      if (mode === 'wall') await page.screenshot({ path: path.join(out, `mode-switch-${viewport.width}.jpg`), type: 'jpeg', quality: 86 });
      await page.keyboard.press('Shift+Tab'); await settle(page);
    }
    // Real touch after keyboard use must not invoke keyboard scroll correction.
    // Capture at click dispatch (after Playwright's preparatory scrolling).
    // Native scroll anchoring may move the page; our correction must stay idle.
    await page.evaluate(() => {
      window.modeTouchTrace = [];
      const scrollBy = window.scrollBy.bind(window);
      window.scrollBy = (...args) => {
        window.modeTouchTrace.at(-1)?.corrections.push(args);
        return scrollBy(...args);
      };
      document.querySelector('.mode-row').addEventListener('click', () => {
        window.modeTouchTrace.push({ y: scrollY, keyboard: document.activeElement.matches(':focus-visible'), corrections: [] });
      }, true);
    });
    for (const mode of ['wall', 'local', 'overall']) {
      await page.locator(`#mode-${mode}`).tap(); await settle(page);
      const trace = await page.evaluate(() => ({ ...window.modeTouchTrace.at(-1), after: scrollY, mode: experiment.mode }));
      assert.equal(trace.mode, mode);
      assert.equal(trace.keyboard, false);
      assert.deepEqual(trace.corrections, [], JSON.stringify({ viewport, ...trace }));
      touchModeSwitches.push({ viewport, ...trace });
    }
    await ctx.close();
  }

  for (const spec of pages) {
    const shortContext = await context({ width: 568, height: 320 }), shortPage = await shortContext.newPage();
    await shortPage.goto(origin + spec.route); await ready(shortPage, spec.id);
    const before = await state(shortPage, spec.id);
    await shortPage.locator('.method-link').focus(); await shortPage.keyboard.press('Enter');
    await shortPage.locator('[data-return-scene]').focus(); await shortPage.keyboard.press('Enter');
    const target = await shortPage.evaluate(() => document.activeElement.id);
    const hit = await centerHit(shortPage, target ? `#${target}` : ":focus", false);
    assert.ok(hit.reachable && hit.focused && hit.focusVisible && hit.focusRingVisible, JSON.stringify({ mountain: spec.id, ...hit }));
    assert.deepEqual(await state(shortPage, spec.id), before);
    shortMethodReturns.push({ mountain: spec.id, ...hit, statePreserved: before });
    await shortContext.close();
  }

  // Rephotograph in a fresh portrait context: do not reuse Chrome's rotated compositor.
  const phone = await context({ width: 390, height: 844 }), touch = await phone.newPage();
  await touch.goto(origin + '/gongga.html'); await ready(touch, 'gongga');
  await touch.locator('[data-offset="200"]').tap(); await touch.waitForFunction(() => gongga.snapshot().offset === 200);
  await touch.locator('#detail-tab').tap();
  const box = await touch.locator('#detail').boundingBox();
  await touch.locator('#detail').tap({ position: { x: box.width / 2, y: box.height / 2 } });
  await touch.evaluate(() => scrollTo(0, 0)); await settle(touch);
  assert.equal(await touch.locator('.site-header').count(), 1);
  assert.match(await touch.locator('#picked').textContent(), /距你 10 m/);
  assert.equal(await touch.locator('#control-distance').textContent(), '25 m');
  await touch.screenshot({ path: path.join(out, 'touch-detail.jpg'), type: 'jpeg', quality: 86 });
  await touch.goto(origin + '/namcha.html?mode=eyes'); await ready(touch, 'namcha-eyes');
  await touch.locator('#map-overlay').scrollIntoViewIfNeeded();
  await touch.locator('#map-overlay [data-id="terrain_low_40km"]').tap();
  assert.equal(await touch.evaluate(() => namcha.snapshot().id), 'terrain_low_40km');
  await settle(touch);
  await touch.screenshot({ path: path.join(out, 'namcha-390-map.jpg'), type: 'jpeg', quality: 86 });
  for (const [id, selector] of [['north30', '#perturb'], ['legacy_false', '#negative']]) {
    await touch.locator('#stations [data-id="max_line"]').tap();
    await touch.locator(selector).tap();
    assert.equal(await touch.evaluate(() => namcha.snapshot().id), id);
    const before = await state(touch, 'namcha-eyes');
    await touch.locator('.method-link').focus(); await touch.keyboard.press('Enter');
    await touch.locator('[data-return-scene]').focus(); await touch.keyboard.press('Enter');
    assert.deepEqual(await state(touch, 'namcha-eyes'), before);
    assert.equal(await touch.evaluate(() => scrollY), 0);
    const focus = await centerHit(touch, '#mountain', false);
    assert.ok(focus.reachable && focus.focused && focus.focusVisible && focus.focusRingVisible && parseFloat(focus.outline) > 0, JSON.stringify(focus));
    await touch.keyboard.press('Tab');
    assert.equal(await touch.evaluate(() => document.activeElement.id), 'marks');
    assert.equal((await centerHit(touch, '#marks', false)).reachable, true);
    counterexampleReturns.push({ id, focus, nextTab: 'marks', statePreserved: before });
  }
  await phone.close();

  assert.deepEqual(errors, []); assert.deepEqual(external, []);
  const report = { passed: true, browser: await browser.version(), mode: 'production', layouts, navigation, wall, shortScreens, counterexampleReturns, portraitKeyboard, touchComparison, shortMethodReturns, modeSwitches, touchModeSwitches, namchaModes, emptyZoomHidden: true, phoneCapture: { viewport: [390, 844], deviceScaleFactor: 1, hasTouch: true, isMobile: true, freshPortraitContext: true, station: 200, detail: '2° × 2°', pick: '0° / 7°: first surface 10 m; maximum-angle foreground 25 m' }, errors, external };
  fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(`PASS three mountains: ${layouts.length} layouts, ${navigation.length} navigation paths, ${wall.length} wall notes, ${shortScreens.length} rotations, ${counterexampleReturns.length} counterexample returns; ${out}`);
} catch (error) {
  console.error(error);
  throw error;
} finally {
  await browser?.close();
  server?.httpServer?.closeAllConnections();
  await server?.close();
}
