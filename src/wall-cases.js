import spec from '../research/wall-width/cases.json' with { type: 'json' };
import data from '../research/wall-width/interactive.json' with { type: 'json' };
import { makeTerrain } from './mesh-section.js';
import { R, smooth, DEG } from './model.js';
export { spec as wallSpec, data as wallData };
export const wallNames = { real: '真实地形', narrow: '假想 · 两翼降低', wall: '假想 · 两翼抬宽' };
export function wallTerrain(model, name) {
  const cfg = spec.cases[name], q = spec.support;
  if (!cfg) throw Error(`Unknown wing case ${name}`);
  return makeTerrain(model, R, null, (lon, lat, h) => {
    const sea = model.local(lon, lat, 0);
    const t = sea[0]*model.dir[0]+sea[2]*model.dir[1];
    const s = Math.abs(sea[0]*model.dir[1]-sea[2]*model.dir[0]);
    const w = smooth(q.sideInner,q.sideFull,s)*(1-smooth(q.sidePlateau,q.sideOuter,s))*smooth(q.alongStart,q.alongFull,t)*(1-smooth(q.alongPlateau,q.alongEnd,t));
    return cfg.mode === 'lower' ? -cfg.metres*w : cfg.mode === 'raiseTo' ? Math.max(0,cfg.metres-h)*w : 0;
  });
}
// Camera-independent direction on the unit sphere, then actual pinhole projection.
export function directionPoint(model, theta, alpha) {
  const a=theta*DEG,b=alpha*DEG,d=Math.cos(a),s=-Math.sin(a);
  return [d*model.dir[0]+s*model.dir[1],model.eye+Math.tan(b),d*model.dir[1]-s*model.dir[0]];
}
// Projective interpolation preserves straight mesh edges; angle lerp does not.
export function envelopeAt(events, theta) {
  let i=events.findIndex(p=>p[0]>=theta);
  if(i<0) return events.at(-1)[1];
  if(i===0) return events[0][1];
  const [a,b]=[events[i-1],events[i]],u=Math.tan(theta*DEG);
  const va=Math.tan(a[1]*DEG)/Math.cos(a[0]*DEG),vb=Math.tan(b[1]*DEG)/Math.cos(b[0]*DEG);
  const v=va+(vb-va)*(u-Math.tan(a[0]*DEG))/(Math.tan(b[0]*DEG)-Math.tan(a[0]*DEG));
  return Math.atan(v*Math.cos(theta*DEG))/DEG;
}

// Find the saddle's gap in the COMPLETE interval union, never in a cropped view.
export function saddleGap(level, theta) {
  const iv=level.intervalsDegrees;
  for(let i=1;i<iv.length;i++) if(iv[i-1][1]<theta&&theta<iv[i][0]) return [iv[i-1][1],iv[i][0]];
  return null;
}
