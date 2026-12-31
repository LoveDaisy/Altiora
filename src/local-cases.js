import manifest from "../research/hidden-valley/cases.json" with { type: "json" };
import { makeTerrain } from "./mesh-section.js";
import { R } from "./model.js";

// Parameters have one authority: the independently verified research manifest.
export const localCases = manifest.cases;
export function localTerrain(model, name) {
  if (!localCases[name]) throw Error(`Unknown local terrain case: ${name}`);
  return makeTerrain(model, R, localCases[name]);
}

// Positive gap under the fixed eye–summit line in the local up plane (m²).
// Split at zero crossings; this is neither visible area nor a 3D volume.
export function sectionMetrics(model, terrain, points = terrain.section(1)) {
  let area = 0;
  const gap = (p) => model.eye + (model.peak[1] - model.eye) * p.d / model.dist - p.y;
  for (let i = 1; i < points.length; i++) {
    const a = gap(points[i - 1]), b = gap(points[i]);
    const dx = points[i].d - points[i - 1].d;
    if (Math.min(a, b) >= 0) area += (a + b) * dx / 2;
    else if (Math.max(a, b) > 0) area += Math.max(a, b) ** 2 * dx / (2 * Math.abs(a - b));
  }
  const minimum = terrain.minimum(points);
  return { minimumHeight: minimum.filled, minimumDistance: minimum.d,
    peakValleyRelief: model.meta.summit.height - minimum.filled,
    areaBelowEyeSummitLine: area };
}
