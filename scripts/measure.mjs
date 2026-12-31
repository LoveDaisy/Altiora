import fs from "node:fs";
import { makeModel } from "../src/model.js";
const meta = JSON.parse(
  fs.readFileSync(new URL("../public/data/meili.json", import.meta.url)),
);
const b = fs.readFileSync(new URL("../public/data/meili.u16", import.meta.url));
const m = makeModel(
  meta,
  new Uint16Array(b.buffer, b.byteOffset, b.length / 2),
);
let changed = 0,
  maxRise = 0;
const bounds = {
  west: Infinity,
  east: -Infinity,
  south: Infinity,
  north: -Infinity,
};
for (let r = 0; r < meta.height; r++)
  for (let c = 0; c < meta.width; c++) {
    const lon = meta.lon0 + c * meta.dLon,
      lat = meta.lat0 + r * meta.dLat,
      h = m.heights[r * meta.width + c],
      d = m.raise(lon, lat, h);
    // Boundary oracle lives in verify_geometry.mjs; this file only measures.
    if (d > 0) {
      changed++;
      maxRise = Math.max(maxRise, d);
      bounds.west = Math.min(bounds.west, lon);
      bounds.east = Math.max(bounds.east, lon);
      bounds.south = Math.min(bounds.south, lat);
      bounds.north = Math.max(bounds.north, lat);
    }
  }
const original = m.section(0);
const originalValley = m.terrain.minimum(original);
const states = [0, 0.5, 0.99, 0.999, 0.9996, 0.9997, 1].map((amount) => {
  const s = m.section(amount);
  const valley = m.terrain.atDistance(s, originalValley.d);
  return {
    amount,
    originalValleySurface: {
      ...valley,
      riseFromOriginal: valley.filled - originalValley.filled,
    },
    sight: m.terrain.assess(amount, originalValley.d, s),
    minimumHeight: m.terrain.minimum(s).filled,
    peakValleyRelief: meta.summit.height - m.terrain.minimum(s).filled,
    alteredSectionSamples: s.filter((p) => p.delta > 1).length,
    visibleAlteredSectionSamples: s.filter((p) => p.delta > 1 && p.visible)
      .length,
  };
});
console.log(
  JSON.stringify(
    {
      grid: {
        vertices: m.heights.length,
        triangles: (meta.width - 1) * (meta.height - 1) * 2,
        sha256: meta.sha256,
      },
      camera: {
        ground: m.ground,
        eye: m.eye,
        azimuth: m.azimuth,
        elevation: m.elevation,
        horizontalDistance: m.dist,
      },
      mask: {
        changedVertices: changed,
        maxRise,
        changedVertexBounds: bounds,
      },
      section: { vertices: original.length, states },
      note: "Visibility counts are mesh cuts along ONE camera-plane section; not a screen-space percentage. Boundaries are interpolated triangles; DEM/local-sphere limitations apply.",
    },
    null,
    2,
  ),
);
