import { makeTerrain } from "./mesh-section.js";
// One terrain definition shared by the mesh, profile, readouts and tests.
export const R = 6371008.8;
export const DEG = Math.PI / 180;
export const CONFIG = Object.freeze({
  fov: 38,
  pitch: 2,
  near: 0.5,
  far: 90000,
  fillStart: 700,
  edge: 900,
  halfWidth: 7000,
});
export const smooth = (a, b, x) => {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
export function makeModel(meta, heights) {
  const o = meta.observer,
    p = meta.summit,
    w = meta.width;
  const lat = o.lat * DEG;
  // Spherical ECEF → observer-centred east, up, south. Metres, scale 1:1.
  function local(lng, lt, h) {
    const la = lt * DEG,
      dl = (lng - o.lon) * DEG,
      rr = R + h;
    return [
      rr * Math.cos(la) * Math.sin(dl),
      rr *
        (Math.sin(la) * Math.sin(lat) +
          Math.cos(la) * Math.cos(lat) * Math.cos(dl)) -
        R,
      -rr *
        (Math.sin(la) * Math.cos(lat) -
          Math.cos(la) * Math.sin(lat) * Math.cos(dl)),
    ];
  }
  function sample(lng, lt, amount = 0) {
    const c = (lng - meta.lon0) / meta.dLon,
      r = (lt - meta.lat0) / meta.dLat;
    if (c < 0 || r < 0 || c > w - 1 || r > meta.height - 1)
      throw Error("Terrain sample outside crop");
    const x = Math.min(w - 2, Math.floor(c)),
      y = Math.min(meta.height - 2, Math.floor(r)),
      u = c - x,
      v = r - y;
    const at = (row, col) => {
      const h = heights[row * w + col];
      return amount === 0
        ? h
        : h +
            amount *
              raise(
                meta.lon0 + col * meta.dLon,
                meta.lat0 + row * meta.dLat,
                h,
              );
    };
    const a = at(y, x),
      b = at(y, x + 1),
      cc = at(y + 1, x),
      d = at(y + 1, x + 1);
    return u + v <= 1
      ? a + (b - a) * u + (cc - a) * v
      : d + (cc - d) * (1 - u) + (b - d) * (1 - v);
  }
  const ground = sample(o.lon, o.lat),
    eye = ground + o.eye;
  const peak = local(p.lon, p.lat, p.height).map(Math.fround),
    dist = Math.hypot(peak[0], peak[2]);
  const dir = [peak[0] / dist, peak[2] / dist];
  function mask(lng, lt) {
    const v = local(lng, lt, 0),
      t = v[0] * dir[0] + v[2] * dir[1],
      side = Math.abs(v[0] * dir[1] - v[2] * dir[0]);
    return (
      smooth(CONFIG.fillStart, CONFIG.fillStart + CONFIG.edge, t) *
      (1 - smooth(dist * 0.8 - CONFIG.edge, dist * 0.8, t)) *
      (1 - smooth(CONFIG.halfWidth - CONFIG.edge, CONFIG.halfWidth, side))
    );
  }
  function raise(lng, lt, h) {
    return Math.max(0, ground - h) * mask(lng, lt);
  }
  const azimuth = (Math.atan2(peak[0], -peak[2]) / DEG + 360) % 360;
  const elevation = Math.atan2(peak[1] - eye, dist) / DEG;
  let terrain;
  const getTerrain = () => (terrain ||= makeTerrain(model, R));
  const section = (amount = 0) => getTerrain().section(amount);
  const model = {
    get terrain() {
      return getTerrain();
    },
    meta,
    heights,
    local,
    sample,
    mask,
    raise,
    ground,
    eye,
    peak,
    dist,
    dir,
    azimuth,
    elevation,
    section,
  };
  return model;
}
