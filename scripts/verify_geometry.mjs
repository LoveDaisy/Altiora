// Independent oracle: rebuild raw vertices/mask without model geometry helpers,
// THREE ray/triangle intersection (not a section envelope), and Plane/Line3 cuts.
import fs from "node:fs";
import assert from "node:assert/strict";
import * as THREE from "three";
import { makeModel } from "../src/model.js";
const meta = JSON.parse(
  fs.readFileSync(new URL("../public/data/meili.json", import.meta.url)),
);
const raw = fs.readFileSync(
  new URL("../public/data/meili.u16", import.meta.url),
);
const heights = new Uint16Array(raw.buffer, raw.byteOffset, raw.length / 2);
const model = makeModel(meta, heights),
  app = model.terrain;
const rad = Math.PI / 180,
  R = 6371008.8,
  o = meta.observer;
const lat0 = o.lat * rad,
  lon0 = o.lon * rad;
// Unit ECEF vectors, projected on an independent ENU basis.
const east = [-Math.sin(lon0), Math.cos(lon0), 0];
const north = [
  -Math.sin(lat0) * Math.cos(lon0),
  -Math.sin(lat0) * Math.sin(lon0),
  Math.cos(lat0),
];
const up = [
  Math.cos(lat0) * Math.cos(lon0),
  Math.cos(lat0) * Math.sin(lon0),
  Math.sin(lat0),
];
const dot = (a, b) => a.reduce((s, v, k) => s + v * b[k], 0);
function local(lon, lat, h) {
  const la = lat * rad,
    lo = lon * rad,
    q = [
      Math.cos(la) * Math.cos(lo),
      Math.cos(la) * Math.sin(lo),
      Math.sin(la),
    ];
  return [
    (R + h) * dot(q, east),
    (R + h) * dot(q, up) - R,
    -(R + h) * dot(q, north),
  ];
}
const c = (o.lon - meta.lon0) / meta.dLon,
  r = (o.lat - meta.lat0) / meta.dLat;
const col = Math.floor(c),
  row = Math.floor(r),
  u = c - col,
  v = r - row;
const a = heights[row * meta.width + col],
  b = heights[row * meta.width + col + 1],
  cc = heights[(row + 1) * meta.width + col],
  dd = heights[(row + 1) * meta.width + col + 1];
const ground =
  u + v <= 1
    ? a + (b - a) * u + (cc - a) * v
    : dd + (cc - dd) * (1 - u) + (b - dd) * (1 - v);
const peak = local(meta.summit.lon, meta.summit.lat, meta.summit.height).map(
  Math.fround,
);
const dist = Math.hypot(peak[0], peak[2]),
  dir = [peak[0] / dist, peak[2] / dist];
const base = new Float32Array(heights.length * 3),
  delta = new Float32Array(base.length);
const ease = (x) => {
  x = Math.max(0, Math.min(1, x));
  return x * x * (3 - 2 * x);
};
let outside = 0,
  changed = 0,
  maxAttributeError = 0,
  maxLiftError = 0;
for (let row = 0; row < meta.height; row++)
  for (let col = 0; col < meta.width; col++) {
    const i = row * meta.width + col,
      lon = meta.lon0 + col * meta.dLon,
      lat = meta.lat0 + row * meta.dLat,
      h = heights[i];
    const sea = local(lon, lat, 0),
      along = sea[0] * dir[0] + sea[2] * dir[1],
      side = Math.abs(sea[0] * dir[1] - sea[2] * dir[0]);
    const weight =
      ease((along - 700) / 900) *
      ease((dist * 0.8 - along) / 900) *
      ease((7000 - side) / 900);
    const dh = Math.max(0, ground - h) * weight,
      p = local(lon, lat, h),
      q = local(lon, lat, h + dh);
    base.set(p, i * 3);
    delta.set(
      q.map((x, k) => x - p[k]),
      i * 3,
    );
    const actual = model.raise(lon, lat, h);
    assert.ok(
      Math.abs(actual - dh) < 1e-6,
      `independent mask at ${row},${col}`,
    );
    maxLiftError = Math.max(maxLiftError, Math.abs(actual - dh));
    // The oracle does not call the tested mask, even for zero/transition cases.
    if (along <= 700 || along >= dist * 0.8 || side >= 7000 || h >= ground) {
      outside++;
      assert.equal(actual, 0);
    }
    if (dh > 0) changed++;
    for (let k = 0; k < 3; k++)
      maxAttributeError = Math.max(
        maxAttributeError,
        Math.abs(base[i * 3 + k] - app.position[i * 3 + k]),
        Math.abs(delta[i * 3 + k] - app.delta[i * 3 + k]),
      );
  }
assert.ok(maxAttributeError < 0.004);
const indices = [];
for (let row = 0; row < meta.height - 1; row++)
  for (let col = 0; col < meta.width - 1; col++) {
    const a = row * meta.width + col,
      b = a + 1,
      c = a + meta.width,
      d = c + 1;
    indices.push(a, c, b, b, c, d);
  }
const geometry = new THREE.BufferGeometry();
const cutIndices = [],
  cutFaces = [];
const planeSide = (i) => base[i * 3] * dir[1] - base[i * 3 + 2] * dir[0];
for (let i = 0; i < indices.length; i += 3) {
  const sides = indices.slice(i, i + 3).map(planeSide);
  if (Math.min(...sides) <= 1e-7 && Math.max(...sides) >= -1e-7) {
    cutIndices.push(...indices.slice(i, i + 3));
    cutFaces.push(i / 3);
  }
}
geometry.setIndex(cutIndices);
const mesh = new THREE.Mesh(
  geometry,
  new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }),
);
const eye = new THREE.Vector3(0, ground + o.eye, 0);
function install(amount, rounded = false) {
  const p = Float64Array.from(base, (v, i) =>
    rounded === "fused"
      ? Math.fround(v + delta[i] * Math.fround(amount))
      : rounded
        ? Math.fround(v + Math.fround(delta[i] * Math.fround(amount)))
        : v + delta[i] * amount,
  );
  geometry.setAttribute("position", new THREE.BufferAttribute(p, 3));
  geometry.computeBoundingSphere();
  geometry.computeBoundingBox();
}
function ray(target) {
  const direction = new THREE.Vector3(...target.pos).sub(eye).normalize();
  const cast = new THREE.Raycaster(eye, direction, 0.5, 90000),
    hits = cast.intersectObject(mesh);
  assert.ok(hits.length, "ray hits mesh");
  const p = hits[0].point;
  return {
    d: p.x * dir[0] + p.z * dir[1],
    y: p.y,
    face: cutFaces[hits[0].faceIndex],
  };
}
// Independent intersection uses THREE Plane/Line3 and all mesh edges, without
// app candidate edges, section samples or minimum reducer.
function cutMinimum() {
  const plane = new THREE.Plane(new THREE.Vector3(dir[1], 0, -dir[0]), 0);
  const attr = geometry.getAttribute("position"),
    A = new THREE.Vector3(),
    B = new THREE.Vector3(),
    Q = new THREE.Vector3();
  const centre = new THREE.Vector3(0, -R, 0);
  let min = { height: Infinity },
    maxPlaneResidual = 0;
  function consider(q) {
    const d = q.x * dir[0] + q.z * dir[1];
    if (d < 0 || d > dist) return;
    const h = q.distanceTo(centre) - R;
    maxPlaneResidual = Math.max(
      maxPlaneResidual,
      Math.abs(plane.distanceToPoint(q)),
    );
    if (h < min.height) min = { height: h, d, pos: q.toArray() };
  }
  for (let i = 0; i < cutIndices.length; i += 3) {
    const points = [];
    for (let k = 0; k < 3; k++) {
      A.fromBufferAttribute(attr, cutIndices[i + k]);
      B.fromBufferAttribute(attr, cutIndices[i + ((k + 1) % 3)]);
      if (plane.distanceToPoint(A) * plane.distanceToPoint(B) > 0) continue;
      if (plane.intersectLine(new THREE.Line3(A, B), Q)) {
        consider(Q);
        points.push(Q.clone());
      }
    }
    if (points.length >= 2)
      consider(
        new THREE.Line3(points[0], points[1]).closestPointToPoint(
          centre,
          true,
          new THREE.Vector3(),
        ),
      );
  }
  return { ...min, maxPlaneResidual };
}
const valley = app.minimum(model.section(0)),
  states = [];
for (const amount of [0, 0.5, 0.99, 0.999, 0.9995, 0.9996, 0.9997, 1]) {
  install(amount);
  const pts = model.section(amount),
    target = app.atDistance(pts, valley.d),
    sight = app.sight(pts, target);
  const downward = new THREE.Raycaster(
    new THREE.Vector3(target.pos[0], 10000, target.pos[2]),
    new THREE.Vector3(0, -1, 0),
  );
  const independentSurface = downward.intersectObject(mesh)[0].point;
  const targetSurfaceErrorM = Math.abs(independentSurface.y - target.y);
  assert.ok(
    targetSurfaceErrorM < 0.003,
    "selected target is on independently reconstructed mesh",
  );
  const check = ray(target),
    peakSight = app.sight(pts, pts.at(-1)),
    peakHit = ray(pts.at(-1));
  assert.ok(
    Math.abs(check.d - sight.hit.d) < 0.003,
    `valley ray at ${amount}: ${check.d} vs ${sight.hit.d}`,
  );
  assert.ok(Math.abs(peakHit.d - peakSight.hit.d) < 0.003);
  const visible = app.visibleSegments(pts);
  let visibleChecks = 0;
  for (const [a, b] of visible
    .filter(([a, b]) => b.d - a.d > 5)
    .filter((_, i) => i % 12 === 0)) {
    const p = app.atDistance([a, b], (a.d + b.d) / 2);
    if (p.d < 2) continue;
    assert.ok(Math.abs(ray(p).d - p.d) < 0.005, "visible segment midpoint ray");
    visibleChecks++;
  }
  const min = cutMinimum(),
    appMin = app.minimum(pts);
  assert.ok(Math.abs(min.height - appMin.filled) < 0.003);
  assert.ok(Math.abs(min.d - appMin.d) < 0.01);
  const planeError = Math.max(
    ...pts.map((p) => Math.abs(p.pos[0] * dir[1] - p.pos[2] * dir[0])),
  );
  assert.ok(planeError < 1e-7);
  states.push({
    amount,
    minimum: min,
    originalValleySurface: {
      height: target.filled,
      d: target.d,
      angle: target.angle,
      visible: sight.visible,
      firstHitKm: sight.hit.d / 1000,
      limitingFoldKm: sight.blocker.d / 1000,
      clearanceDeg: sight.clearance,
    },
    targetSurfaceErrorM,
    independentRay: check,
    peak: {
      visible: peakSight.visible,
      clearanceDeg: peakSight.clearance,
      firstHitKm: peakHit.d / 1000,
      limitingFoldKm: peakSight.blocker.d / 1000,
    },
    sectionPlaneErrorM: planeError,
    visibleMidpointRays: visibleChecks,
  });
}
let lo = 0.999,
  hi = 1;
for (let i = 0; i < 26; i++) {
  const mid = (lo + hi) / 2,
    pts = model.section(mid);
  if (app.sight(pts, app.atDistance(pts, valley.d)).clearance >= 0) hi = mid;
  else lo = mid;
}
// Do not advertise binary-search precision. Roundoff probe at robust endpoints
// also rounds both shader multiply and add to Float32 before raycasting.
const roundingProbe = [];
for (const amount of [0.999, 1]) {
  install(amount, true);
  const pts = model.section(amount),
    target = app.atDistance(pts, valley.d);
  const down = new THREE.Raycaster(
    new THREE.Vector3(target.pos[0], 10000, target.pos[2]),
    new THREE.Vector3(0, -1, 0),
  );
  const surface = down.intersectObject(mesh)[0].point;
  const roundedHit = ray({ pos: surface.toArray() }),
    hit = ray(target);
  roundingProbe.push({
    amount,
    roundedSurfaceY: surface.y,
    roundedSurfaceVisible: Math.abs(roundedHit.d - valley.d) < 0.01,
    roundedSurfaceFirstHitKm: roundedHit.d / 1000,
    roundedRayToUnroundedTargetFirstHitKm: hit.d / 1000,
    unroundedFirstHitKm: app.sight(pts, target).hit.d / 1000,
  });
}
// Earlier implementation's two errors are orthogonal: sampling misses a line
// minimum, and that lon/lat line is not the camera plane in the first place.
const oldSample = (t) => {
  const lon = o.lon + (meta.summit.lon - o.lon) * t,
    lat = o.lat + (meta.summit.lat - o.lat) * t;
  return {
    h: model.sample(lon, lat),
    pos: model.local(lon, lat, model.sample(lon, lat)),
  };
};
const legacy = Array.from({ length: 1001 }, (_, i) => oldSample(i / 1000));
const c0 = (o.lon - meta.lon0) / meta.dLon,
  r0 = (o.lat - meta.lat0) / meta.dLat,
  c1 = meta.summit.col,
  r1 = meta.summit.row;
const crossings = [0, 1];
for (const [a, b] of [
  [c0, c1],
  [r0, r1],
  [c0 + r0, c1 + r1],
])
  for (let k = Math.ceil(Math.min(a, b)); k < Math.max(a, b); k++) {
    const t = (k - a) / (b - a);
    if (t > 0 && t < 1) crossings.push(t);
  }
const oldMin = Math.min(...legacy.map((p) => p.h)),
  lineMin = Math.min(...crossings.map((t) => oldSample(t).h));
const legacyAudit = {
  sampledMinimumM: oldMin,
  exactLonLatLineMinimumM: lineMin,
  samplingBiasM: oldMin - lineMin,
  maximumOffCameraPlaneM: Math.max(
    ...legacy.map((p) => Math.abs(p.pos[0] * dir[1] - p.pos[2] * dir[0])),
  ),
  cameraPlaneMinimumM: valley.filled,
};
assert.ok(Math.abs(legacyAudit.samplingBiasM - 1.522104) < 0.001);
const roundedCritical = [];
for (const amount of [0.9995, 0.9996, 0.9997]) {
  for (const arithmetic of ["ideal", "separate", "fused"]) {
    install(amount, arithmetic === "ideal" ? false : arithmetic);
    const target = app.atDistance(model.section(amount), valley.d);
    const down = new THREE.Raycaster(
      new THREE.Vector3(target.pos[0], 10000, target.pos[2]),
      new THREE.Vector3(0, -1, 0),
    );
    const surface = down.intersectObject(mesh)[0].point,
      hit = ray({ pos: surface.toArray() });
    const visible = Math.abs(hit.d - valley.d) < 0.01;
    const assessment = app.assess(amount, valley.d);
    const prediction =
      arithmetic === "ideal"
        ? assessment
        : assessment.alternatives.find((p) => p.arithmetic === arithmetic);
    assert.equal(
      prediction.visible,
      visible,
      `independent rounded-surface ray ${amount} ${arithmetic}`,
    );
    assert.ok(Math.abs(prediction.hit.d - hit.d) < 0.003);
    assert.equal(
      visible,
      amount === 0.9997 || (amount === 0.9996 && arithmetic !== "separate"),
    );
    roundedCritical.push({
      amount,
      arithmetic,
      visible,
      firstHitKm: hit.d / 1000,
    });
  }
}
assert.equal(app.assess(0.9996, valley.d).roundingSensitive, true);
const report = {
  method:
    "Raw-data ECEF/basis vertices + independently reconstructed fill; THREE ray/triangle and Plane/Line3 all-edge cuts",
  boundary: {
    vertices: heights.length,
    independentlyProtected: outside,
    changed,
    maxLiftErrorM: maxLiftError,
    maxAttributeErrorM: maxAttributeError,
  },
  originalValley: { d: valley.d, height: valley.filled },
  legacyAudit,
  states,
  critical: {
    computedBracketFraction: [lo, hi],
    reportablePercentBracket: [99.9, 100],
    reason:
      "Float32/raster and source-grid limitations dominate binary-search digits; fixed original horizontal valley location",
  },
  shaderRoundingProbe: roundingProbe,
  roundedCriticalProbe: roundedCritical,
  caveat:
    "Exact stored-mesh lines are not raster visibility or a prediction of field visibility. Heights rounded to metres; source ~30m, delivered ~60m. No refractive model.",
};
console.log(JSON.stringify(report, null, 2));
