import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createHash } from "node:crypto";
import { makeModel, CONFIG } from "../src/model.js";
const meta = JSON.parse(
  fs.readFileSync(new URL("../public/data/meili.json", import.meta.url)),
);
const buf = fs.readFileSync(
  new URL("../public/data/meili.u16", import.meta.url),
);
const m = makeModel(
  meta,
  new Uint16Array(buf.buffer, buf.byteOffset, buf.length / 2),
);
test("delivered grid dimensions, hash and native pixel-centre transform", () => {
  assert.equal(buf.length, meta.width * meta.height * 2);
  assert.equal(createHash("sha256").update(buf).digest("hex"), meta.sha256);
  assert.ok(Math.abs(meta.lon0 - (98 + 1940 / 3600)) < 1e-10);
  assert.ok(Math.abs(meta.lat0 - (29 - 1370 / 3600)) < 1e-10);
  assert.ok(
    Math.abs(m.sample(meta.summit.lon, meta.summit.lat) - meta.summit.height) <
      1e-8,
  );
});
test("triangle interpolation and observer ground independently match delivered cell", () => {
  const c = (meta.observer.lon - meta.lon0) / meta.dLon,
    r = (meta.observer.lat - meta.lat0) / meta.dLat,
    x = Math.floor(c),
    y = Math.floor(r),
    u = c - x,
    v = r - y;
  assert.ok(u + v > 1);
  const b = m.heights[y * meta.width + x + 1],
    cc = m.heights[(y + 1) * meta.width + x],
    d = m.heights[(y + 1) * meta.width + x + 1];
  assert.ok(
    Math.abs(m.ground - (d + (cc - d) * (1 - u) + (b - d) * (1 - v))) < 1e-8,
  );
  assert.ok(Math.abs(m.ground - 3433.092) < 1e-6);
});
test("camera plane cuts rendered triangles and resolves valley extrema", () => {
  const t = m.terrain,
    base = m.section(0),
    full = m.section(1);
  assert.equal(base.length, 698);
  for (const p of base)
    assert.ok(Math.abs(p.pos[0] * m.dir[1] - p.pos[2] * m.dir[0]) < 1e-7);
  const valley = t.minimum(base),
    min = t.minimum(full);
  assert.ok(Math.abs(valley.filled - 1997.361155) < 0.001);
  assert.ok(Math.abs(valley.d - 3952.296141) < 0.001);
  assert.ok(Math.abs(min.filled - 2999.105071) < 0.001);
  for (const amount of [0, 0.5, 0.99, 0.999, 1]) {
    const pts = m.section(amount),
      sight = t.sight(pts, t.atDistance(pts, valley.d));
    assert.equal(sight.visible, amount === 1);
    if (amount === 0.99) {
      assert.ok(Math.abs(sight.hit.d - 2174.252294) < 0.01);
      assert.ok(Math.abs(sight.blocker.d - 2539.928835) < 0.01);
    }
    const peak = t.sight(pts, pts.at(-1));
    assert.equal(peak.visible, false);
    assert.ok(Math.abs(peak.clearance + 0.023888642) < 1e-7);
  }
});
test("visibility splits inside a rising triangle segment at the angular envelope", () => {
  const t = m.terrain,
    e = m.eye;
  const p = (d, y) => ({
    d,
    y,
    pos: [m.dir[0] * d, y, m.dir[1] * d],
    angle: (Math.atan2(y - e, d) * 180) / Math.PI,
    h: y,
    filled: y,
  });
  const pts = [p(0, e - 1), p(10, e + 1), p(20, e), p(30, e + 6)];
  const visible = t.visibleSegments(pts);
  assert.equal(visible.length, 2);
  assert.ok(Math.abs(visible[1][0].d - 24) < 1e-10);
  assert.equal(visible[1][1].d, 30);
});
test("sphere model agrees with independent WGS84 ECEF and pinhole within declared tolerance", () => {
  const independent = JSON.parse(
    fs.readFileSync(
      new URL("../docs/evidence/independent-geometry.json", import.meta.url),
    ),
  );
  assert.ok(Math.abs(m.azimuth - independent.azimuth_deg) < 0.03);
  assert.ok(Math.abs(m.elevation - independent.elevation_deg) < 0.03);
  const ndc =
    Math.tan(((m.elevation - CONFIG.pitch) * Math.PI) / 180) /
    Math.tan(((CONFIG.fov / 2) * Math.PI) / 180);
  assert.ok(Math.abs(ndc - independent.projected_y_ndc) < 0.002);
});

test("99.96% exposes arithmetic visibility reversal", () => {
  const t = m.terrain,
    d = t.minimum(m.section()).d;
  const r = t.assess(0.9996, d);
  assert.equal(r.visible, true);
  assert.equal(r.roundingSensitive, true);
  assert.equal(r.alternatives[0].visible, false);
  assert.ok(Math.abs(r.alternatives[0].hit.d - 3945.471) < 0.01);
  assert.equal(r.alternatives[1].visible, true);
  for (const amount of [0.9995, 0.9997, 1])
    assert.equal(t.assess(amount, d).roundingSensitive, false);
});
