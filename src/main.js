import { setReadingContext } from './reading.js';
import { mountNavigation } from './navigation.js';
import { keepMeiliFocusVisible } from './meili-focus.js';
import * as THREE from "three";
import { makeModel, CONFIG, DEG } from "./model.js";
import { localCases, localTerrain, sectionMetrics } from "./local-cases.js";
import { wallTerrain, wallData, wallNames, wallSpec } from './wall-cases.js';
import { makeWallView } from './wall-view.js';
mountNavigation();
document.querySelector('.workbench').addEventListener('focusin', keepMeiliFocusVisible);
const $ = (id) => document.getElementById(id);
const fmt = (n, d = 0) =>
  n.toLocaleString("zh-CN", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
let model,
  mesh,
  camera,
  renderer,
  uniforms,
  amount = 0,
  queued = false,
  selectedDistance,
  originalValley,
  sectionState,
  sightState;
let activeTerrain, mode = "overall", localName = "hidden_dig";
let wallName = 'real', wallIndex = 3, wallView;
const drawWall = () => wallView?.draw(mode, amount === 0 ? 'real' : wallName, wallIndex, $('wall-lines').checked);
const viewport = $("viewport");
async function init() {
  const [mr, hr] = await Promise.all([
    fetch("/data/meili.json"),
    fetch("/data/meili.u16"),
  ]);
  if (!mr.ok || !hr.ok)
    throw Error("地形文件读取失败，请用 README 中的本地服务器启动。");
  const meta = await mr.json(),
    buf = await hr.arrayBuffer();
  if (buf.byteLength !== meta.width * meta.height * 2)
    throw Error("地形文件长度不正确");
  model = makeModel(meta, new Uint16Array(buf));
  activeTerrain = model.terrain;
  const { position: pos, delta, info, index: idx } = model.terrain;
  originalValley = model.terrain.minimum(model.section(0));
  selectedDistance = originalValley.d;
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("delta", new THREE.BufferAttribute(delta, 3));
  geo.setAttribute("heightInfo", new THREE.BufferAttribute(info, 2));
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  uniforms = { fill: { value: 0 }, highlight: { value: 0 }, diagnostic: { value: 0 }, wings: { value: 0 } };
  // Smooth only the lighting normals: positions, indices and deformation stay exact.
  geo.computeVertexNormals();
  const filledGeo = geo.clone();
  const filledPositions = new Float32Array(pos.length);
  for (let i = 0; i < pos.length; i++) filledPositions[i] = pos[i] + delta[i];
  filledGeo.setAttribute("position", new THREE.BufferAttribute(filledPositions, 3));
  filledGeo.computeVertexNormals();
  const normalDelta = new Float32Array(pos.length);
  for (let i = 0; i < pos.length; i++)
    normalDelta[i] = filledGeo.attributes.normal.array[i] - geo.attributes.normal.array[i];
  geo.setAttribute("normalDelta", new THREE.BufferAttribute(normalDelta, 3));
  filledGeo.dispose();
  const material = new THREE.MeshStandardMaterial({ roughness: 1, metalness: 0 });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = `attribute vec3 delta; attribute vec3 normalDelta;
      attribute vec2 heightInfo; uniform float fill; uniform float diagnostic; uniform float wings;
      varying vec2 terrainInfo; varying float terrainSlope;
` + shader.vertexShader;
    shader.vertexShader = shader.vertexShader
      .replace("#include <beginnormal_vertex>", `vec3 objectNormal = normalize(normal + normalDelta * fill);
        terrainSlope = objectNormal.y;`)
      .replace("#include <begin_vertex>", `vec3 transformed = position + delta * fill; terrainInfo = heightInfo; terrainInfo.x += heightInfo.y * fill * wings;`);
    shader.fragmentShader = `uniform float fill; uniform float highlight; uniform float diagnostic;
      varying vec2 terrainInfo; varying float terrainSlope;
` + shader.fragmentShader;
    shader.fragmentShader = shader.fragmentShader.replace("#include <color_fragment>", `
      float snow = smoothstep(4500.,5200.,terrainInfo.x) * smoothstep(.18,.72,terrainSlope);
      vec3 rock = mix(vec3(.13,.20,.17),vec3(.36,.34,.30),smoothstep(3100.,4700.,terrainInfo.x));
      diffuseColor.rgb = mix(rock, vec3(.87,.92,.96), snow);
      if(highlight>.5 && terrainInfo.y*fill>1.) diffuseColor.rgb = mix(diffuseColor.rgb,vec3(.10,.35,.80),.68);
    `);
    // The local experiment isolates direct geometry. Flat, fixed view-space
    // lighting depends only on the rendered triangle, never hidden neighbours
    // or cast shadows. Baseline and changes use exactly this same rule.
    shader.fragmentShader = shader.fragmentShader.replace("#include <opaque_fragment>", `
      if(diagnostic>.5) {
        vec3 faceNormal = normalize(cross(dFdx(vViewPosition),dFdy(vViewPosition)));
        float lit = .45 + .55 * abs(dot(faceNormal, normalize(vec3(-.4,.7,.6))));
        vec3 rock = mix(vec3(.13,.20,.17),vec3(.36,.34,.30),smoothstep(3100.,4700.,terrainInfo.x));
        float snow = smoothstep(4500.,5200.,terrainInfo.x);
        outgoingLight = mix(rock,vec3(.87,.92,.96),snow) * lit;
        if(highlight>.5 && abs(terrainInfo.y*fill)>1.) outgoingLight = mix(outgoingLight,vec3(.10,.35,.80),.68);
      }
      #include <opaque_fragment>
    `).replace("#include <fog_fragment>", `if(diagnostic<.5) {\n#include <fog_fragment>\n}`);
  };
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#bbcedb");
  scene.fog = new THREE.FogExp2("#bbcedb", 0.000023);
  scene.add(new THREE.HemisphereLight(0xabc6e4, 0x4b483a, 1.25));
  const sun = new THREE.DirectionalLight(0xffe4c5, 2.4);
  sun.position.set(-23000, 28000, 14000);
  sun.target.position.set(model.dir[0] * 12000, 1500, model.dir[1] * 12000);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -32000, right: 32000, top: 32000, bottom: -32000, near: 100, far: 100000 });
  sun.shadow.bias = -0.00015;
  sun.shadow.normalBias = 8;
  scene.add(sun, sun.target);
  mesh = new THREE.Mesh(geo, material);
  mesh.frustumCulled = false;
  mesh.castShadow = mesh.receiveShadow = true;
  const deformDepthShader = (shader) => {
    shader.uniforms.fill = uniforms.fill;
    shader.vertexShader = "attribute vec3 delta; uniform float fill;\n" + shader.vertexShader;
    shader.vertexShader = shader.vertexShader.replace("#include <begin_vertex>", "vec3 transformed = position + delta * fill;");
  };
  const shadowDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
  shadowDepthMaterial.onBeforeCompile = deformDepthShader;
  mesh.customDepthMaterial = shadowDepthMaterial;
  // ShadowMap mutates customDepthMaterial.side; camera depth must own a
  // separate material while sharing the identical vertex deformation.
  const cameraDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, side: material.side });
  cameraDepthMaterial.onBeforeCompile = deformDepthShader;
  scene.add(mesh);
  camera = new THREE.PerspectiveCamera(CONFIG.fov, 1, CONFIG.near, CONFIG.far);
  camera.position.set(0, model.eye, 0);
  camera.lookAt(
    model.dir[0] * 1000,
    model.eye + Math.tan(CONFIG.pitch * DEG) * 1000,
    model.dir[1] * 1000,
  );
  renderer = new THREE.WebGLRenderer({
    antialias: true,
    preserveDrawingBuffer: true,
  });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  viewport.appendChild(renderer.domElement);
  renderer.domElement.setAttribute(
    "aria-label",
    "飞来寺附近望向卡瓦格博的真实高程网格山景",
  );
  renderer.domElement.setAttribute("role", "img");
  $("loading").remove();
  wallView = makeWallView(model,camera,viewport);
  function render() {
    queued = false;
    renderer.render(scene, camera);
    drawDetail();
    drawWall();
  }
  const detail = document.createElement("div");
  detail.id = "local-detail";
  detail.hidden = true;
  detail.innerHTML = '<canvas aria-label="同一山景的固定取框放大"></canvas><span></span>';
  viewport.after(detail);
  const detailSource = document.createElement("div");
  detailSource.id = "detail-source";
  detailSource.hidden = true;
  detailSource.setAttribute("aria-hidden", "true");
  detail.after(detailSource);
  const detailCanvas = detail.querySelector("canvas");
  function drawDetail() {
    if (mode !== "local") return;
    const source = renderer.domElement;
    if (!source.width || !source.height || !detail.clientWidth) return;
    const ratio = renderer.getPixelRatio();
    detailCanvas.width = Math.round(detail.clientWidth * ratio);
    detailCanvas.height = Math.round(detailCanvas.width * .65);
    const sw = detailCanvas.width / 3, sh = detailCanvas.height / 3;
    const visibleLocation = localName.startsWith("visible");
    // Two disclosed position-specific crops; each stays fixed through changes,
    // original hold, and amplitude switches at the same location. Actual 3×.
    const cy = source.height * (visibleLocation ? .64 : .84);
    detailCanvas.getContext("2d").drawImage(source, (source.width - sw) / 2, cy - sh / 2, sw, sh, 0, 0, detailCanvas.width, detailCanvas.height);
    Object.assign(detailSource.style, { width: `${sw / ratio}px`, height: `${sh / ratio}px`, left: `${(source.width - sw) / 2 / ratio}px`, top: `${(cy - sh / 2) / ratio}px` });
    detail.querySelector("span").textContent = `${visibleLocation ? "8 km 坡面" : "谷底一带"} · 固定取框 3×`;
  }
  function requestRender() {
    if (!queued) {
      queued = true;
      requestAnimationFrame(render);
    }
  }
  const resize = () => {
    const w = viewport.clientWidth,
      h = viewport.clientHeight;
    renderer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    const p = new THREE.Vector3(...model.peak).project(camera);
    $("peak-label").style.left = `${(p.x + 1) * 50}%`;
    $("peak-label").style.top = `${(1 - p.y) * 50}%`;
    drawSection();
    requestRender();
  };
  new ResizeObserver(resize).observe(viewport);
  resize();
  $("peak-h").textContent = `模型峰顶 ${fmt(meta.summit.height)} 米`;
  $("angle").textContent = `${fmt(model.elevation, 2)}° · 不变`;
  $("distance").textContent = `${fmt(model.dist / 1000, 2)} 千米`;
  $("fixed").textContent =
    `眼高 ${fmt(model.eye, 1)} 米 · 方位 ${fmt(model.azimuth, 2)}° · 俯仰 +${CONFIG.pitch}°。均不随滑杆变化。`;
  $("coordinates").textContent =
    `模型峰顶：${meta.summit.lat.toFixed(5)}°N，${meta.summit.lon.toFixed(5)}°E；原生 DEM 局部峰值 ${fmt(meta.nativeSummit.height, 1)} 米。`;
  $("mask-description").textContent =
    `仅整体填谷：沿观察点到峰顶方向，距观察点 0.7–${fmt((model.dist * 0.8) / 1000, 2)} 千米内，中心线两侧各 7 千米。边缘以 0.9 千米平滑过渡；只把低于 ${fmt(model.ground, 1)} 米的地面抬高到该高度。100% 表示到达这一假想填谷目标，过渡带不强行填平。`;
  function update(value) {
    const next = Math.max(0, Math.min(100, Number(value))) / 100;
    if (next !== amount) renderer.shadowMap.needsUpdate = true;
    amount = next;
    uniforms.fill.value = amount;
    $("hold-original").classList.toggle("at-baseline", mode === "overall" && amount === 0 && heldAmount === null);
    $("fill").value = amount * 100;
    document.querySelectorAll("[data-fill]").forEach(b => b.setAttribute("aria-pressed", String(Number(b.dataset.fill) === amount * 100)));
    $("fill-value").textContent = `${Number((amount * 100).toFixed(2))}%`;
    $("fill").setAttribute(
      "aria-valuetext",
      `填谷 ${Number((amount * 100).toFixed(2))}%`,
    );
    $("state-label").textContent = mode === "wall" ? wallNames[amount === 0 ? "real" : wallName] : mode === "local"
      ? amount === 0 ? "对照 · 原始地形" : `假想 · ${$("local-case").selectedOptions[0].textContent}`
      : amount === 0
        ? "原始地形"
        : `假想填谷 ${Number((amount * 100).toFixed(2))}%`;
    drawSection();
    requestRender();
  }
  function applyTerrain(terrain) {
    activeTerrain = terrain;
    geo.dispose(); // Release replaced GPU buffers before uploading the new case.
    geo.setAttribute("delta", new THREE.BufferAttribute(terrain.delta, 3));
    geo.setAttribute("heightInfo", new THREE.BufferAttribute(terrain.info, 2));
    const endpoint = new THREE.BufferGeometry();
    const positions = new Float32Array(pos.length);
    for (let i = 0; i < positions.length; i++) positions[i] = pos[i] + terrain.delta[i];
    endpoint.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    endpoint.setIndex(geo.index);
    endpoint.computeVertexNormals();
    const nd = new Float32Array(pos.length);
    for (let i = 0; i < nd.length; i++) nd[i] = endpoint.attributes.normal.array[i] - geo.attributes.normal.array[i];
    geo.setAttribute("normalDelta", new THREE.BufferAttribute(nd, 3));
    endpoint.dispose();
    renderer.shadowMap.needsUpdate = true;
  }
  let overallAmount = 0;
  function setMode(next, name = localName) {
    releaseOriginal();
    if (mode === "overall") overallAmount = amount;
    mode = next; localName = name;
    const url = new URL(location.href);
    if (next === 'overall') url.searchParams.delete('mode');
    else url.searchParams.set('mode', next);
    history.replaceState(null, '', url);
    $("local-case").value = name;
    applyTerrain(next === "wall" ? wallTerrain(model, wallName) : next === "local" ? localTerrain(model, name) : model.terrain);
    uniforms.diagnostic.value = Number(next !== "overall");
    uniforms.wings.value = Number(next === "wall");
    $("mode-overall").setAttribute("aria-pressed", String(next === "overall"));
    $("mode-local").setAttribute("aria-pressed", String(next === "local"));
    $("mode-wall").setAttribute("aria-pressed", String(next === "wall"));
    document.querySelector('.explorer').classList.toggle('wall-mode',next === 'wall');
    document.body.classList.toggle('wall-active', next === 'wall');
    const titles = {overall:['填平眼前的峡谷','站在飞来寺附近，望向卡瓦格博。改变眼前谷地，追踪遮挡。'],local:['只挖填一小块','同样的改动，放在哪里会改变眼前的山？'],wall:['山脊两翼','固定穿峰剖面，比较两翼；山不动，再抬一条量线。']};
    document.querySelector('h1').textContent=next==='overall'?'梅里雪山':'梅里 · '+titles[next][0];
    document.querySelector('.intro p').textContent=next==='overall'?'先猜：把澜沧江大峡谷填平，雪山会矮多少？':titles[next][1];
    document.querySelector('.experiment').textContent=next==='wall'?'表面模型 · 假想两翼':'表面模型 · 假想挖填';
    document.title=titles[next][0]+' · Altiora';
    setReadingContext('meili', next);
    $('comparison-baseline').textContent = next === 'wall'
      ? '与真实两翼比较；穿峰剖面和峰顶不变。'
      : next === 'local' ? '从未填谷的原貌出发；本组原貌也用诊断光照。'
      : '相机与峰顶不动；与同机位原貌比较。';
    $('hold-original').textContent = next === 'wall' ? '按住看真实两翼' : '按住看原貌';
    $('wall-controls').hidden=next!=='wall';
    $('wall-analysis').hidden=next!=='wall';
    $("overall-controls").hidden = next !== "overall";
    $("local-controls").hidden = next !== "local";
    detail.hidden = next !== "local";
    detailSource.hidden = next !== "local";
    $("near-full").hidden = next !== "overall";
    $("highlight").closest("label").hidden = next !== "overall";
    $("fill-help").textContent = next === "wall" ? "绿色含中心 · 金色仍过线但已分离 · 隐藏量线看山" : next === "local" ? "先看山，再看剖面；按住原貌查验。" : "拖动看坡面如何抬升，再按住对照。";
    document.querySelector(".scene-note").textContent = next === "wall" ? "同网格 · 固定 2∶1 画幅、38° 竖视场 · 固定逐面诊断光照 · 无雾与投射阴影" : next === "local"
      ? "局部组：固定逐面光照 · 无投影阴影、雾和平滑法线 · 原貌同规则"
      : "GLO 派生表面 · 示意雪色与光影 · 高差不夸张 · 固定相机";
    $("highlight").checked = false; uniforms.highlight.value = 0;
    selectedDistance = next === "local" ? localCases[name].centerAlong : originalValley.d;
    update(next !== "overall" ? 100 : overallAmount * 100);
    const view = next === 'wall' ? wallSpec.camera : { verticalFovDegrees: CONFIG.fov, pitchDegrees: CONFIG.pitch, nearMetres: CONFIG.near, farMetres: CONFIG.far };
    camera.fov = view.verticalFovDegrees; camera.near = view.nearMetres; camera.far = view.farMetres;
    camera.lookAt(model.dir[0]*1000, model.eye+Math.tan(view.pitchDegrees*DEG)*1000, model.dir[1]*1000);
    resize();
    keepMeiliFocusVisible();
  }
  let heldAmount = null;
  const releaseOriginal = () => {
    if (heldAmount === null) return;
    const saved = heldAmount;
    heldAmount = null;
    $("hold-original").setAttribute("aria-pressed", "false");
    $("fill").disabled = false;
    $("local-case").disabled = false;
    $("mode-overall").disabled = $("mode-local").disabled = $("mode-wall").disabled = false;
    $("wall-case").disabled = false;
    document.querySelectorAll("[data-fill]").forEach(b => b.disabled = false);
    update(saved * 100);
  };
  const holdOriginal = () => {
    if (heldAmount !== null) return;
    heldAmount = amount;
    update(0);
    $("fill").disabled = true;
    $("local-case").disabled = true;
    $("mode-overall").disabled = $("mode-local").disabled = $("mode-wall").disabled = true;
    $("wall-case").disabled = true;
    document.querySelectorAll("[data-fill]").forEach(b => b.disabled = true);
    $("hold-original").setAttribute("aria-pressed", "true");
    $("state-label").textContent = "对照 · 原始地形";
  };
  const hold = $("hold-original");
  hold.disabled = false;
  hold.setAttribute("aria-pressed", "false");
  hold.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    hold.setPointerCapture(e.pointerId);
    holdOriginal();
  });
  for (const event of ["pointerup", "pointercancel", "lostpointercapture", "blur"])
    hold.addEventListener(event, releaseOriginal);
  hold.addEventListener("keydown", (e) => {
    if ([" ", "Enter"].includes(e.key)) { e.preventDefault(); holdOriginal(); }
  });
  hold.addEventListener("keyup", (e) => {
    if ([" ", "Enter"].includes(e.key)) { e.preventDefault(); releaseOriginal(); }
  });
  window.addEventListener("blur", releaseOriginal);
  document.addEventListener("visibilitychange", () => { if (document.hidden) releaseOriginal(); });
  function expand(value) {
    document.querySelector(".explorer").classList.toggle("expanded", value);
    $("enlarge").setAttribute("aria-pressed", String(value));
    $("enlarge").textContent = value ? "收起山景 · Esc" : "展开山景";
    document.body.style.overflow = value ? "hidden" : "";
    for (const el of document.querySelectorAll("header, .intro, .workbench, #notes, footer")) el.inert = value;
    $("enlarge").focus({ preventScroll: true });
  }
  $("enlarge").addEventListener("click", () => expand($("enlarge").getAttribute("aria-pressed") !== "true"));
  window.addEventListener("keydown", (e) => {
    if (!document.querySelector(".explorer").classList.contains("expanded")) return;
    if (e.key === "Escape") expand(false);
    if (e.key === "Tab") {
      const controls = [$("scene-pick"), $("sight-marker"), $("enlarge")];
      const next = (controls.indexOf(document.activeElement) + (e.shiftKey ? 2 : 1)) % controls.length;
      e.preventDefault(); controls[next].focus({ preventScroll: true });
    }
  });
  $("fill").disabled = false;
  $("reset").disabled = false;
  $("highlight").disabled = false;
  $("fill").addEventListener("input", (e) => update(e.target.value));
  $("mode-overall").addEventListener("click", () => setMode("overall"));
  $("mode-local").addEventListener("click", () => setMode("local"));
  $('mode-wall').addEventListener('click',()=>setMode('wall'));
  $('wall-case').addEventListener('change',e=>{wallName=e.target.value;setMode('wall');});
  document.querySelectorAll('[data-wall-case]').forEach(btn=>btn.addEventListener('click',()=>{
    wallName=btn.dataset.wallCase;
    $('wall-case').value=wallName;
    setMode('wall');
  }));
  function setWallLevel(index) { wallIndex=Math.max(0,Math.min(wallData.levels.length-1,Number(index)));drawWall(); }
  $('wall-level').addEventListener('input',e=>setWallLevel(e.target.value));
  $('wall-lines').addEventListener('change',drawWall);
  $('wall-before').addEventListener('click',()=>setWallLevel(wallData.levels.indexOf(wallName==='wall'?.869:.760)));
  $('wall-after').addEventListener('click',()=>setWallLevel(wallData.levels.indexOf(wallName==='wall'?.871:.762)));
  document.querySelectorAll('[data-wall-q]').forEach(b=>b.addEventListener('click',()=>setWallLevel(wallData.levels.indexOf(Number(b.dataset.wallQ)))));
  $("local-case").addEventListener("change", (e) => setMode("local", e.target.value));
  function select(d) {
    selectedDistance = Math.max(1, Math.min(model.dist, d));
    drawSection();
    requestRender();
  }
  $("profile").addEventListener("pointerdown", (e) => {
    const svg = $("profile");
    const point = new DOMPoint(e.clientX, e.clientY).matrixTransform(
      svg.getScreenCTM().inverse(),
    );
    const left = 44,
      right = 16,
      W = svg.viewBox.baseVal.width;
    select(((point.x - left) / (W - left - right)) * model.dist);
  });
  $("profile").addEventListener("keydown", (e) => {
    const steps = {
      ArrowLeft: -100,
      ArrowRight: 100,
      Home: -model.dist,
      End: model.dist,
    };
    if (e.key in steps) {
      e.preventDefault();
      select(selectedDistance + steps[e.key]);
    }
  });
  $("sight-marker").addEventListener("click", () => select(sightState.hit.d));
  $("scene-pick").addEventListener("click", (e) => {
    const box = viewport.getBoundingClientRect();
    const ndcY =
      e.detail === 0 ? 0 : 1 - (2 * (e.clientY - box.top)) / box.height;
    const direction = new THREE.Vector3(0, ndcY, 0.5)
      .unproject(camera)
      .sub(camera.position);
    const along = direction.x * model.dir[0] + direction.z * model.dir[1];
    const slope = direction.y / along;
    for (let i = 1; i < sectionState.length; i++) {
      const a = sectionState[i - 1],
        b = sectionState[i];
      const ga = a.y - model.eye - slope * a.d,
        gb = b.y - model.eye - slope * b.d;
      if (ga <= 0 && gb >= 0) {
        select(a.d + ((b.d - a.d) * -ga) / (gb - ga));
        return;
      }
    }
    $("scene-message").textContent =
      "此方向在剖面范围内无地面落点；保留上次选点及其视线。";
  });
  $("pick-valley").addEventListener("click", () => select(originalValley.d));
  $("pick-blocker").addEventListener("click", () => {
    if (sightState.blocker) select(sightState.blocker.d);
  });
  $("pick-peak").addEventListener("click", () => select(model.dist));
  document.querySelectorAll('[data-fill]').forEach(button => {
    button.disabled = false;
    button.addEventListener('click', () => update(Number(button.dataset.fill)));
  });
  setReadingContext('meili', 'overall');
  $("near-full").addEventListener("click", () => update(99));
  $("reset").addEventListener("click", () => {
    releaseOriginal();
    if (mode !== "overall") setMode("overall");
    overallAmount = 0;
    wallName = 'real'; wallIndex = 3;
    $('wall-case').value = 'real'; $('wall-lines').checked = true;
    $('wall-details').open = false;
    localName = "hidden_dig";
    $("local-case").value = localName;
    selectedDistance = originalValley.d;
    $("highlight").checked = false;
    uniforms.highlight.value = 0;
    update(0);
  });
  $("highlight").addEventListener("change", (e) => {
    uniforms.highlight.value = Number(e.target.checked);
    requestRender();
  });
  window.experiment = {
    model,
    camera,
    renderer,
    mesh,
    uniforms,
    setFill: update,
    setMode,
    setWallLevel,
    get wall() { return wallView.snapshot; },
    projectWall: (theta,alpha) => wallView.project(theta,alpha),
    get mode() { return mode; },
    get localName() { return localName; },
    get terrain() { return activeTerrain; },
    setDiagnostic(value) { uniforms.diagnostic.value = Number(value); renderer.shadowMap.needsUpdate = true; requestRender(); },
    captureDepth() {
      // Verification only: the same deformed triangles, depth packing instead
      // of colour. Restore the ordinary material immediately after readback.
      const previousOverride = scene.overrideMaterial, previousDraw = mesh.onBeforeRender;
      cameraDepthMaterial.side = material.side;
      mesh.onBeforeRender = function (...args) {
        const drawn = args[4];
        if (drawn !== cameraDepthMaterial || drawn.side !== material.side)
          throw Error("Camera depth draw must match the main material face culling");
        previousDraw.apply(this, args);
      };
      let pixels;
      try {
        scene.overrideMaterial = cameraDepthMaterial;
        renderer.render(scene, camera);
        const gl = renderer.getContext();
        pixels = new Uint8Array(gl.drawingBufferWidth * gl.drawingBufferHeight * 4);
        gl.readPixels(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      } finally {
        scene.overrideMaterial = previousOverride;
        mesh.onBeforeRender = previousDraw;
      }
      renderer.render(scene, camera);
      drawDetail();
      return pixels;
    },
    select,
    get sight() {
      return sightState;
    },
    get originalValley() {
      return originalValley;
    },
    get amount() {
      return amount;
    },
    snapshot() {
      return {
        amount,
        mode, localName,
        position: camera.position.toArray(),
        quaternion: camera.quaternion.toArray(),
        fov: camera.fov,
        peak: new THREE.Vector3(...model.peak).project(camera).toArray(),
        section: sectionState,
        sight: sightState,
      };
    },
  };
  update(0);
  const entryMode = new URLSearchParams(location.search).get("mode");
  if (["local", "wall"].includes(entryMode)) setMode(entryMode);
}
function calculationStatus(sight) {
  return sight.roundingSensitive
    ? "取整敏感 · 不同计算对遮挡判断不一致"
    : sight.visible
      ? "视线可通 · 不保证像素可辨"
      : "被前坡遮挡";
}
function arithmeticDetail(sight) {
  const modes = [{ label: "理想计算", ...sight }, ...sight.alternatives.map((p) => ({
    ...p, label: p.arithmetic === "separate" ? "Float32 分步乘加" : "Float32 融合乘加",
  }))];
  return modes.map((p) => `${p.label}：${p.visible ? "通视" : "被挡"}（首次落点 ${fmt(p.hit.d, 3)} m）`).join("；") + "。";
}
function drawSection() {
  const terrain = activeTerrain,
    pts = terrain.section(amount),
    orig = model.section(0);
  $("scene-message").textContent = "";
  sectionState = pts;
  const target = terrain.atDistance(pts, selectedDistance);
  sightState = terrain.assess(amount, selectedDistance, pts);
  const { hit, blocker, visible, clearance, roundingSensitive } = sightState;
  const status = calculationStatus(sightState);
  $("arithmetic-detail").textContent = arithmeticDetail(sightState);
  const valleyNow = terrain.atDistance(pts, originalValley.d);
  const valleySight = terrain.assess(amount, originalValley.d, pts);
  const peakSight = terrain.sight(pts, pts.at(-1));
  const W = Math.max(320, $("profile").clientWidth),
    left = 44,
    right = 16;
  const scale = (W - left - right) / model.dist,
    H = scale * (6700 - 1100) + 48,
    base = H - 24;
  const x = (d) => left + d * scale,
    y = (h) => base - (h - 1100) * scale;
  const path = (arr) =>
    arr.map((p, i) => `${i ? "L" : "M"}${x(p.d)},${y(p.y)}`).join(" ");
  const fillPath =
    path(pts) +
    [...orig]
      .reverse()
      .map((p) => `L${x(p.d)},${y(p.y)}`)
      .join(" ") +
    "Z";
  const visiblePath = terrain
    .visibleSegments(pts)
    .map(([a, b]) => `M${x(a.d)},${y(a.y)}L${x(b.d)},${y(b.y)}`)
    .join(" ");
  const ticks = [2000, 4000, 6000]
    .map(
      (h) =>
        `<text x="${left - 8}" y="${y(h) + 4}" text-anchor="end">${h}</text>`,
    )
    .join("");
  const xticks = [0, 5, 10, 15]
    .map((d) => `<text x="${x(d * 1000)}" y="${H - 4}">${d} km</text>`)
    .join("");
  $("profile").setAttribute("viewBox", `0 0 ${W} ${H}`);
  $("profile").setAttribute("aria-valuenow", Math.round(selectedDistance));
  $("profile").setAttribute("aria-valuemax", Math.round(model.dist));
  $("profile").setAttribute(
    "aria-valuetext",
    `距眼睛 ${fmt(target.d / 1000, 2)} 千米，${status}`,
  );
  $("profile").innerHTML = `${ticks}${xticks}<text x="4" y="14">米*</text>
    <path d="${fillPath}" fill="#d4d5d6"/>
    <path d="${path(orig)}" stroke="#747779" stroke-width="1" fill="none"/>
    <path d="${path(pts)}" stroke="#999" stroke-width="1" fill="none"/>
    <path d="${visiblePath}" stroke="#1d5fbf" stroke-width="2.5" fill="none"/>
    <line x1="${left}" y1="${y(model.eye)}" x2="${x(target.d)}" y2="${y(target.y)}" stroke="#926323" stroke-dasharray="5 4"/>
    <line x1="${left}" y1="${y(model.eye)}" x2="${x(hit.d)}" y2="${y(hit.y)}" stroke="#1d5fbf"/>
    <line x1="${x(originalValley.d)}" y1="${y(originalValley.y)}" x2="${x(valleyNow.d)}" y2="${y(valleyNow.y)}" stroke="#747779" stroke-dasharray="2 3"/>
    <circle cx="${left}" cy="${y(model.eye)}" r="3" fill="#141414"/><text x="${left + 6}" y="${y(model.eye) - 10}">眼睛</text>
    <circle cx="${x(originalValley.d)}" cy="${y(originalValley.y)}" r="4" fill="white" stroke="#747779"/><text x="${x(originalValley.d) + 7}" y="${y(originalValley.y) + 15}">原谷底</text>
    <circle cx="${x(target.d)}" cy="${y(target.y)}" r="5" fill="white" stroke="#926323" stroke-width="2"/>
    ${visible ? "" : `<circle cx="${x(hit.d)}" cy="${y(hit.y)}" r="4" fill="#1d5fbf"/>`}
    ${blocker && !visible ? `<path d="M${x(blocker.d) - 4},${y(blocker.y) - 7}l4,7l4,-7" fill="none" stroke="#926323"/>` : ""}
    <text x="${W - right}" y="${y(pts.at(-1).y) - 10}" text-anchor="end">峰顶方向</text>`;
  const isValley = selectedDistance === originalValley.d;
  const isPeak = selectedDistance === model.dist;
  const name = isValley
    ? "原谷底位置的当前表面"
    : isPeak
      ? "模型峰顶"
      : "所选坡面";
  $("selection-title").textContent = name;
  $("selection-status").textContent = status;
  $("selection-detail").textContent =
    `${fmt(target.d / 1000, 3)} km · 高程 ${fmt(target.filled, 1)} m · 仰角 ${fmt(target.angle, 4)}°。` +
    (roundingSensitive
      ? "取整敏感，三种运算分类见下；尚不能断言绘制表面通视。"
      : visible
        ? "理想蓝色沿线抵达选点。"
        : `同一方向先碰到 ${fmt(hit.d / 1000, 3)} km 的坡面；限制仰角的坡折在 ${fmt(blocker.d / 1000, 3)} km。`);
  $("clearance").textContent = Number.isFinite(clearance)
    ? `${clearance >= 0 ? "+" : ""}${fmt(clearance, 6)}°`
    : "—";
  const pixels = Math.abs(
    (((Math.tan((target.angle - CONFIG.pitch) * DEG) -
      Math.tan((target.angle - clearance - CONFIG.pitch) * DEG)) /
      Math.tan((CONFIG.fov * DEG) / 2)) *
      viewport.clientHeight) /
      2,
  );
  $("pixel-gap").textContent = Number.isFinite(pixels)
    ? `至前方折点的角差在此视口约 ${fmt(pixels, pixels < 0.001 ? 6 : 3)} CSS 像素；线、像素可辨与实景可见是三件事。`
    : "";
  $("rise").textContent =
    `${valleyNow.filled >= originalValley.filled ? "+" : ""}${fmt(valleyNow.filled - originalValley.filled)} 米`;
  $("relief").textContent =
    `${fmt(model.meta.summit.height - terrain.minimum(pts).filled)} 米`;
  $("explanation").textContent = valleySight.roundingSensitive
    ? "原谷底位置取整敏感。上方三种读数随当前选点变化；点击“原谷底位置”复核，不能据此认定绘制表面通视。"
    : valleySight.visible
      ? "原谷底位置的表面在网格中刚能通视；与前坡的角隙远小于一个像素，不能据此声称人眼已能辨认。"
      : `填谷 ${Number((amount * 100).toFixed(2))}%：原谷底位置仍在前坡后面。试试 99% 与 100%，再点“限制坡折”。`;
  $('perception-note').hidden = mode !== 'overall' || amount < .99;
  $('perception-note').textContent = valleySight.roundingSensitive
    ? '此处的通视判定对取整敏感；通视不等于人眼可辨。'
    : valleySight.visible ? '网格中刚能通视；微小角隙不代表人眼能分辨。'
    : '此处仍被前坡遮挡；通视变化不等于人眼可辨。';
  if (mode === 'overall') $('fill-help').textContent = amount >= .99
    ? '99%与100%的画面差异极小。视线通达是几何判定；100%的微小角隙不代表人眼能分辨。'
    : '拖动抬升谷地，留意山脚与峰顶；按住看原貌。';
  if (mode === "local") {
    const baseline = sectionMetrics(model, model.terrain, orig);
    const current = sectionMetrics(model, terrain, pts);
    const reliefDelta = current.peakValleyRelief - baseline.peakValleyRelief;
    const areaDelta = (current.areaBelowEyeSummitLine - baseline.areaBelowEyeSummitLine) / 1e6;
    const descriptions = {
      hidden_dig: "谷底挖深，最低处降低约 715 米。直接可见几何不变。",
      hidden_raise: "谷底抬高 250 米，改动仍藏在前坡后。换到 8 km 坡面比较同幅度。",
      visible_raise: "同样抬高 250 米，放在 8 km 的可见坡面，画面会改变。",
      raise_718: "局部抬高 718 米，部分补丁露出，原谷底位置仍被挡。整体半填时原谷底也被挡。",
      visible_718: "8 km 坡面抬高 718 米；用固定局部与原貌定位变化。",
    };
    const patch = localCases[localName];
    $("local-mask-description").textContent = `当前局部案例：中心距观察者 ${fmt(patch.centerAlong / 1000, 3)} km、横向偏移 ${fmt(patch.centerSide)} m；沿向/横向半径 ${fmt(patch.radiusAlong)} / ${fmt(patch.radiusSide)} m，解析中心幅度 ${patch.amplitude > 0 ? "+" : ""}${fmt(patch.amplitude)} m。向边缘平滑衰减至零；网格离散后的最大位移略小于中心幅度。按住原貌时实际增量为零。`;
    $("case-help").textContent = descriptions[localName];
    $("local-metrics").textContent = `峰谷高差 ${fmt(current.peakValleyRelief)} m（${reliefDelta >= 0 ? "+" : ""}${fmt(reliefDelta)}） · 线下面积变化（相对原貌）${areaDelta >= 0 ? "+" : ""}${fmt(areaDelta, 3)} km²`;
    $("explanation").textContent = "直视几何相同不保证光影相同；本组用统一诊断光照隔离阴影与法线传播。面积为整段剖面在眼睛—峰顶直线下的正间隙，不是可见面积或壮观程度。";
  }
  if(mode === 'wall') $('explanation').textContent='完整穿峰剖面逐点不变；选点、首次落点与峰顶仍用同一三角网计算。中心天际线略高于被挡的峰顶方向。两翼变形不等于只改变宽度。';
  $('section-heading').textContent=mode==='wall'?'完整穿峰剖面 · 三态相同':'沿剖面追踪遮挡';
  $("local-mask-description").hidden = mode !== "local";
  $("peak-h").textContent =
    `模型峰顶 ${fmt(model.meta.summit.height)} m · 被近脊遮挡`;
  $("peak-label").title =
    `方向投影，非可见地物。近脊高出峰顶方向 ${fmt(-peakSight.clearance, 6)}°。`;
  // All points in this plane have the same image column. Target and first hit
  // share a pixel direction; a single hollow reticle denotes a ray, not x-ray terrain.
  const project = (p) => new THREE.Vector3(...p.pos).project(camera);
  const ndc = project(target),
    viewH = viewport.clientHeight;
  const inFrame = ndc.y >= -1 && ndc.y <= 1;
  const projectedTop = ((1 - ndc.y) * viewH) / 2;
  const top = inFrame
    ? projectedTop
    : viewH - 16;
  const marker = $("sight-marker");
  marker.classList.toggle("low", inFrame && projectedTop > viewH - 72);
  marker.style.top = `${top}px`;
  marker.style.left = `${(ndc.x + 1) * 50}%`;
  marker.classList.toggle("outside", !inFrame);
  $("sight-marker-text").textContent =
    `${inFrame ? "" : "↓ 画外方向 · "}${isValley ? "原谷底" : isPeak ? "峰顶" : "选点"}方向 · ${roundingSensitive ? "取整敏感 · 计算分类不同" : visible ? "视线可通" : `前坡 ${fmt(hit.d / 1000, 2)} km 截断`}`;
  $("selection-status").textContent = `${inFrame ? "" : "方向在画外 · "}${status}`;
  $("sight-marker").setAttribute("aria-label", `${$("sight-marker-text").textContent}；点击选中首次落点`);
  $("sight-marker").title =
    "此符号只标视线方向；点击选中首次落点。被遮挡的目标没有画在山体上。";
  $("pick-blocker").disabled = !blocker;
}
init().catch((e) => {
  console.error(e);
  $("loading").textContent =
    `地形暂时无法展开：${e.message}。请确认浏览器支持 WebGL 2，刷新重试。`;
});
