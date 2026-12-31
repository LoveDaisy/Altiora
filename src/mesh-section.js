// Geometry uses the very Float32 attributes and triangle indices sent to WebGL.
// No lon/lat sampling, distance grid or angular epsilon enters the envelope.
const degrees = 180 / Math.PI;
export function makeTerrain(model, radius, patch = null, radialChange = null) {
  const height = (p) => Math.hypot(p[0], p[1] + radius, p[2]) - radius;
  const { meta, heights, dir } = model;
  const position = new Float32Array(heights.length * 3);
  const delta = new Float32Array(position.length);
  const info = new Float32Array(heights.length * 2);
  for (let r = 0; r < meta.height; r++)
    for (let c = 0; c < meta.width; c++) {
      const i = r * meta.width + c,
        lon = meta.lon0 + c * meta.dLon,
        lat = meta.lat0 + r * meta.dLat,
        h = heights[i],
        sea = patch ? model.local(lon, lat, 0) : null,
        along = sea ? sea[0] * dir[0] + sea[2] * dir[1] : 0,
        side = sea ? sea[0] * dir[1] - sea[2] * dir[0] : 0,
        weight = patch ? Math.max(0, 1 - ((along - patch.centerAlong) / patch.radiusAlong) ** 2 - ((side - patch.centerSide) / patch.radiusSide) ** 2) ** 2 : 0,
        dh = radialChange ? radialChange(lon, lat, h) : patch ? patch.amplitude * weight : model.raise(lon, lat, h),
        p = model.local(lon, lat, h),
        q = model.local(lon, lat, h + dh);
      position.set(p, i * 3);
      // Local and wing cases use the research Float32 endpoint convention. Store the
      // endpoint-minus-baseline so GPU, section and diagnostics share it exactly.
      delta.set(q.map((v, k) => (patch || radialChange)
        ? Math.fround(position[i * 3 + k] + Math.fround(v - p[k])) - position[i * 3 + k]
        : v - p[k]), i * 3);
      info.set([h, dh], i * 2);
    }
  const index = new Uint32Array((meta.width - 1) * (meta.height - 1) * 6);
  let k = 0;
  for (let r = 0; r < meta.height - 1; r++)
    for (let c = 0; c < meta.width - 1; c++) {
      const a = r * meta.width + c,
        b = a + 1,
        cc = a + meta.width;
      index.set([a, cc, b, b, cc, cc + 1], k);
      k += 6;
    }
  const cross = (p) => p[0] * dir[1] - p[2] * dir[0];
  const vertex = (i, amount, arithmetic = "ideal") =>
    [0, 1, 2].map((k) => {
      const a = position[i * 3 + k],
        b = delta[i * 3 + k];
      if (arithmetic === "separate")
        return Math.fround(a + Math.fround(Math.fround(amount) * b));
      if (arithmetic === "fused")
        return Math.fround(a + Math.fround(amount) * b);
      return a + amount * b;
    });
  // Radial lifting cannot change a vertex's side of this vertical plane.
  const sides = Array.from(heights, (_, i) => cross(vertex(i, 0)));
  const edges = new Map();
  for (let i = 0; i < index.length; i += 3) {
    const ids = [index[i], index[i + 1], index[i + 2]];
    if (ids.every((j) => sides[j] > 1e-8) || ids.every((j) => sides[j] < -1e-8))
      continue;
    for (let j = 0; j < 3; j++) {
      let a = ids[j],
        b = ids[(j + 1) % 3];
      if (a > b) [a, b] = [b, a];
      if (
        sides[a] * sides[b] <= 0 ||
        Math.abs(sides[a]) < 1e-8 ||
        Math.abs(sides[b]) < 1e-8
      )
        edges.set(`${a}:${b}`, [a, b]);
    }
  }
  function point(pos, original = pos) {
    const d = pos[0] * dir[0] + pos[2] * dir[1];
    const h = height(original),
      filled = height(pos);
    return {
      d,
      t: d / model.dist,
      pos,
      original,
      y: pos[1],
      h,
      filled,
      delta: filled - h,
      angle: Math.atan2(pos[1] - model.eye, d) * degrees,
    };
  }
  function section(amount = 0, arithmetic = "ideal") {
    const pts = [];
    for (const [a, b] of edges.values()) {
      const p = vertex(a, amount, arithmetic),
        q = vertex(b, amount, arithmetic),
        s = cross(p),
        t = cross(q);
      if (Math.abs(s - t) < 1e-12) continue;
      const u = Math.max(0, Math.min(1, s / (s - t)));
      const v = p.map((x, k) => x + u * (q[k] - x));
      const orig = vertex(a, 0).map(
        (x, k) => x + u * (position[b * 3 + k] - x),
      );
      pts.push(point(v, orig));
    }
    pts.sort((a, b) => a.d - b.d);
    const unique = pts.filter((p, i) => i === 0 || p.d - pts[i - 1].d > 1e-6);
    const start = atDistance(unique, 0),
      end = atDistance(unique, model.dist);
    const result = [
      start,
      ...unique.filter((p) => p.d > 1e-6 && p.d < model.dist - 1e-6),
      end,
    ];
    let horizon = -Infinity;
    for (const p of result) {
      p.visible = p.angle > horizon;
      horizon = Math.max(horizon, p.angle);
    }
    return result;
  }
  function atDistance(pts, d) {
    d = Math.max(pts[0].d, Math.min(pts.at(-1).d, d));
    let i = 1;
    while (i < pts.length - 1 && pts[i].d < d) i++;
    const a = pts[i - 1],
      b = pts[i],
      t = (d - a.d) / (b.d - a.d);
    // Original follows the same material coordinates; a fixed-distance baseline
    // must be queried from section(0), since radial lift moves the mesh in x/z.
    const original =
      a.original && b.original
        ? a.original.map((v, k) => v + t * (b.original[k] - v))
        : undefined;
    return point(
      a.pos.map((v, k) => v + t * (b.pos[k] - v)),
      original,
    );
  }
  // On a straight segment, (y-eye)/d is monotone. Solve the exact horizon
  // crossing rather than colouring a whole segment from its far endpoint.
  function visibleSegments(pts) {
    let horizon = -Infinity;
    const result = [];
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1],
        b = pts[i];
      const sa = a.d === 0 ? -Infinity : (a.y - model.eye) / a.d;
      const sb = (b.y - model.eye) / b.d;
      horizon = Math.max(horizon, sa);
      if (sb > horizon) {
        let begin = a;
        if (sa < horizon) {
          const t =
            (model.eye + horizon * a.d - a.y) /
            (b.y - a.y - horizon * (b.d - a.d));
          begin = atDistance([a, b], a.d + t * (b.d - a.d));
        }
        result.push([begin, b]);
      }
      horizon = Math.max(horizon, sb);
    }
    return result;
  }
  function sight(pts, target) {
    const slope = (target.y - model.eye) / target.d;
    let hit = target;
    for (let i = 1; i < pts.length && pts[i - 1].d < target.d - 1e-6; i++) {
      const a = pts[i - 1],
        b = pts[i].d > target.d ? target : pts[i];
      const ga = a.y - model.eye - slope * a.d,
        gb = b.y - model.eye - slope * b.d;
      if (ga <= 0 && gb >= 0) {
        const d = a.d + ((b.d - a.d) * -ga) / (gb - ga || 1);
        if (d < target.d - 1e-5) {
          hit = atDistance([a, b], d);
          break;
        }
      }
    }
    // Full preceding envelope, independent of the early first-hit exit above.
    let horizon = -Infinity,
      blocker = null;
    for (const p of pts)
      if (p.d > 1e-6 && p.d < target.d - 1e-5 && p.angle > horizon) {
        horizon = p.angle;
        blocker = p;
      }
    return {
      target,
      hit,
      blocker,
      visible: hit.d >= target.d - 1e-5,
      clearance: target.angle - horizon,
    };
  }
  // Arithmetic modes are diagnostics, not a promise about a particular GPU's
  // shader compiler. A classification disagreement must be exposed to users.
  function assess(amount, d, ideal = section(amount)) {
    const result = sight(ideal, atDistance(ideal, d));
    const alternatives = ["separate", "fused"].map((arithmetic) => {
      const pts = section(amount, arithmetic);
      return { arithmetic, ...sight(pts, atDistance(pts, d)) };
    });
    return {
      ...result,
      alternatives,
      roundingSensitive: alternatives.some((p) => p.visible !== result.visible),
    };
  }
  function minimum(pts) {
    let best = pts.reduce((a, b) => (a.filled < b.filled ? a : b));
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1],
        b = pts[i],
        v = a.pos.map((x, k) => b.pos[k] - x);
      const q = [a.pos[0], a.pos[1] + radius, a.pos[2]];
      const t =
        -q.reduce((s, x, k) => s + x * v[k], 0) /
        v.reduce((s, x) => s + x * x, 0);
      if (t > 0 && t < 1) {
        const p = atDistance([a, b], a.d + t * (b.d - a.d));
        if (p.filled < best.filled) best = p;
      }
    }
    return best;
  }
  return {
    position,
    delta,
    info,
    index,
    section,
    atDistance,
    sight,
    assess,
    minimum,
    visibleSegments,
  };
}
