/** Reader-facing controls, comparison baselines and chapter returns on the built static site. */
import { chromium } from 'playwright-core';
import { staticServer } from './static-server.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const flag = process.argv.indexOf('--out');
assert.ok(flag >= 0 && process.argv[flag + 1], 'Supply --out /absolute/external/evidence');
const out = path.resolve(process.argv[flag + 1]);
assert.ok(out !== process.cwd() && !out.startsWith(process.cwd() + path.sep), 'Keep evidence outside delivery tree');
fs.mkdirSync(out, { recursive: true });
const chrome = process.env.CHROME || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(fs.existsSync);
const contract = JSON.parse(fs.readFileSync('public/article-links.json'));
const articleURL = (id, anchor) => contract.articles.find(a => a.id === id).url + '#' + anchor;
const errors = [], records = [], returns = [];
const server = await staticServer();
const origin = `http://127.0.0.1:${server.httpServer.address().port}`;
let browser;
try {
  browser = await chromium.launch({ executablePath: chrome, headless: true, args: ['--enable-unsafe-swiftshader'] });
  for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }, { width: 320, height: 740 }]) {
    const mobile = viewport.width < 600;
    const context = await browser.newContext({ viewport, deviceScaleFactor: 1, isMobile: mobile, hasTouch: mobile, reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`); });
    // Explicit navigation mock verifies the contract, not the upstream article rendering.
    await context.route('https://wonderloom.space/**', r => r.fulfill({ contentType: 'text/html', body: '<p>Local article destination probe</p>' }));
    const settle = () => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    const meiliReady = () => page.waitForFunction(() => !!window.experiment);
    const trackReady = id => page.waitForFunction(id => {
      const s = window.namchaParallax?.snapshot();
      return s?.displayed?.id === id && !s.pending && !s.error;
    }, id);
    const act = async selector => {
      await page.locator(selector).evaluate(e => e.scrollIntoView({ block: 'center' }));
      if (mobile) await page.locator(selector).tap(); else await page.locator(selector).click();
    };
    async function shot(name, data) {
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
      await settle();
      const file = `${viewport.width}-${name}.png`;
      await page.screenshot({ path: path.join(out, file), fullPage: true });
      records.push({ viewport, name, screenshot: file, ...data });
    }
    async function hold(selector, during, after) {
      await page.locator(selector).evaluate(e => e.scrollIntoView({ block: 'center' }));
      const box = await page.locator(selector).boundingBox();
      const x = box.x + box.width / 2, y = box.y + box.height / 2;
      const hit = await page.evaluate(({x,y,selector}) => document.querySelector(selector).contains(document.elementFromPoint(x,y)), {x,y,selector});
      assert.equal(hit, true, `actual hit target ${selector}`);
      if (mobile) {
        const cdp = await context.newCDPSession(page);
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
        await during();
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: 4, y: 4 }] });
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
        await after(); await cdp.detach();
      } else {
        await page.mouse.move(x,y); await page.mouse.down(); await during();
        await page.mouse.move(4,4); await page.mouse.up(); await after();
      }
    }
    async function chapter(selector, expected, expectedMode) {
      assert.equal(await page.locator(selector).getAttribute('href'), expected);
      await act(selector); await page.waitForURL(expected);
      await page.goBack();
      if (expectedMode?.startsWith('meili:')) {
        await meiliReady();
        assert.equal(await page.evaluate(() => experiment.mode), expectedMode.split(':')[1]);
      } else if (expectedMode === 'parallax') await trackReady('s00');
      else if (expectedMode === 'eyes') await page.waitForFunction(() => namcha.ready);
      returns.push({ viewport, expected, modeAfterBack: expectedMode, probe: 'intercepted destination + actual browser Back' });
    }
    await page.goto(origin); await meiliReady();
    assert.match(await page.locator('.intro p').textContent(), /先猜/);
    const camera = await page.evaluate(() => experiment.snapshot().position);
    await shot('meili-original', { amount: 0 });
    const range = await page.locator('#fill').boundingBox();
    const position = { x: range.width * .65, y: range.height / 2 };
    if (mobile) await page.locator('#fill').tap({ position });
    else await page.locator('#fill').click({ position });
    const pointerAmount = await page.evaluate(() => experiment.amount);
    assert.ok(pointerAmount > .5 && pointerAmount < .8, 'native pointer/touch range input raises terrain');
    records.push({ viewport, name: 'native-fill-input', pointerAmount });
    await page.locator('#fill').focus(); await page.keyboard.press('Home');
    assert.equal(await page.evaluate(() => experiment.amount), 0);
    for (const value of [50, 99, 100]) {
      await act(`[data-fill="${value}"]`);
      assert.equal(await page.evaluate(() => experiment.amount), value / 100);
      assert.deepEqual(await page.evaluate(() => experiment.snapshot().position), camera);
      assert.equal(await page.locator(`[data-fill="${value}"]`).getAttribute('aria-pressed'), 'true');
      if (value >= 99) {
        assert.match(await page.locator('#fill-help').textContent(), /视线通达.*几何判定.*不代表人眼能分辨/);
        assert.equal(await page.locator('#perception-note').isVisible(), true);
      }
      const sight = await page.evaluate(() => ({ visible: experiment.sight.visible, roundingSensitive: experiment.sight.roundingSensitive }));
      assert.equal(sight.visible, value === 100);
      await shot(`meili-${value}`, { amount: value / 100, sight });
    }
    await hold('#hold-original', async () => {
      assert.equal(await page.evaluate(() => experiment.amount), 0);
      assert.equal(await page.locator('[data-fill="50"]').isDisabled(), true);
    }, async () => assert.equal(await page.evaluate(() => experiment.amount), 1));
    for (const key of ['Space', 'Enter']) {
      await page.locator('#hold-original').focus(); await page.keyboard.down(key);
      assert.equal(await page.evaluate(() => experiment.amount), 0);
      await page.keyboard.up(key); assert.equal(await page.evaluate(() => experiment.amount), 1);
    }
    await act('#reset');
    assert.equal(await page.evaluate(() => experiment.amount), 0);
    for (const mode of ['local', 'wall']) {
      await act('#mode-' + mode);
      assert.equal(new URL(page.url()).searchParams.get('mode'), mode);
      const expected = articleURL(2, mode === 'wall' ? 'mountain-wall' : 'hidden-valley');
      assert.equal(await page.locator('[data-context-article]').getAttribute('href'), expected);
      assert.match(await page.locator('#comparison-baseline').textContent(), mode === 'wall' ? /真实两翼.*剖面和峰顶不变/ : /未填谷.*诊断光照/);
      if (mode === 'local') {
        await page.selectOption('#local-case', 'hidden_raise');
        await act('[data-reading-context] summary');
        assert.match(await page.locator('[data-reading-context] details').innerText(), /不叠加整体填谷/);
      } else {
        for (const name of ['narrow', 'wall']) {
          await page.locator(`[data-wall-case="${name}"]`).click();
          assert.equal(await page.evaluate(() => experiment.wall.name), name);
          await shot('meili-wings-' + name, { mode, name });
        }
        await page.locator('#wall-level').focus(); await page.keyboard.press('End');
        assert.equal(await page.locator('#wall-level').inputValue(), '7');
      }
      await hold('#hold-original', async () => assert.equal(await page.evaluate(() => experiment.amount), 0), async () => assert.equal(await page.evaluate(() => experiment.amount), 1));
      await shot('meili-' + mode, { mode });
      await chapter('[data-context-article]', expected, 'meili:' + mode);
      await page.goto(origin + `/?mode=${mode}#notes`); await meiliReady();
      assert.equal(await page.locator('#notes').getAttribute('open'), '');
      await act('[data-return-scene]');
      assert.equal(new URL(page.url()).searchParams.get('mode'), mode);
      await act('#reset');
      assert.equal(await page.evaluate(() => experiment.mode), 'overall');
      assert.equal(new URL(page.url()).searchParams.has('mode'), false);
    }
    await page.goto(origin + '/gongga.html'); await page.waitForFunction(() => !!window.gongga?.snapshot());
    assert.equal(await page.locator('#occlusion-notice').isVisible(), false);
    await act('[data-offset="175"]'); await page.waitForFunction(() => gongga.snapshot().offset === 175);
    assert.equal(await page.locator('#occlusion-notice').isVisible(), false);
    await shot('gongga-175', await page.evaluate(() => gongga.snapshot()));
    await page.locator('#station').focus(); await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => gongga.snapshot().offset === 200);
    assert.equal(await page.locator('#occlusion-notice').isVisible(), true);
    await shot('gongga-200', await page.evaluate(() => gongga.snapshot()));
    await act('#return-window'); await page.waitForFunction(() => gongga.snapshot().offset === 175);
    assert.equal(await page.locator('#occlusion-notice').isVisible(), false);
    assert.equal(await page.locator('#station').evaluate(e => e === document.activeElement), true);
    await act('#reset'); await page.waitForFunction(() => gongga.snapshot().offset === 0);
    await chapter('[data-context-article]', articleURL(2,'viewpoint-parallax'));
    await page.goto(origin + '/namcha.html'); await trackReady('s00');
    await shot('namcha-A', { station: 's00' });
    await act('[data-station="s12"]'); await trackReady('s12');
    assert.match(await page.locator('#track-legend').innerText(), /同一近坡点.*同一远坡点/s);
    assert.doesNotMatch(await page.locator('#track-legend').innerText(), /\d/);
    assert.match(await page.locator('#track-compare-prompt').innerText(), /现在是B.*按住看A/);
    await shot('namcha-B', { station: 's12' });
    await hold('#track-hold', async () => { await trackReady('s00'); assert.equal(await page.locator('#track-hold').getAttribute('aria-pressed'), 'true'); assert.match(await page.locator('#track-compare-prompt').innerText(), /正在按住看A/); }, async () => trackReady('s12'));
    await page.locator('#track-hold').focus(); await page.keyboard.down('Space'); await trackReady('s00');
    await page.keyboard.up('Space'); await trackReady('s12');
    await page.locator('#track-distance').focus(); await page.keyboard.press('Home'); await trackReady('s00');
    await chapter('#track-experiment [data-context-article]', articleURL(2,'viewpoint-parallax'), 'parallax');
    await act('#mode-eyes'); await page.waitForFunction(() => namcha.ready);
    await act('#stations [data-id="west_8_12km"]');
    assert.equal(await page.evaluate(() => namcha.snapshot().id), 'west_8_12km');
    await shot('namcha-eyes-west', { station: 'west_8_12km' });
    await chapter('#legacy-experiment [data-context-article]', articleURL(1,'relative-height'), 'eyes');
    await page.goto(origin + '/method.html');
    for (const id of ['meili','gongga','namcha']) {
      await act(`nav[aria-label="方法目录"] a[href="#${id}"]`);
      await act(`#${id} summary`);
      assert.equal(await page.locator(`#${id} details`).getAttribute('open'), '');
    }
    assert.match(await page.locator('#meili').innerText(), /flat_to_eye.*100%.*曲率/s);
    assert.match(await page.locator('#gongga').innerText(), /25 m.*10 m/s);
    assert.match(await page.locator('#namcha').innerText(), /7782.*500 m/s);
    await shot('method-conditions', { expanded: ['meili','gongga','namcha'] });
    await context.close();
  }
  assert.deepEqual(errors, []);
  fs.writeFileSync(path.join(out,'verification.json'), JSON.stringify({ passed:true, browser:await browser.version(), hosting:'ordinary static HTTP', inputs:'real clicks, taps, trusted CDP touch hold/outside release, keyboard', articleScope:'contract destination mock only; upstream render and cross-repo integration not covered', records, returns, errors }, null, 2));
  console.log(`PASS ${records.length} recorded scenes and ${returns.length} article round trips; no browser errors`);
} finally { await browser?.close(); await server.close(); }
