// Short local oracle export. Does not modify application or dependencies.
import fs from 'node:fs';
import path from 'node:path';
import { makeModel, CONFIG } from '../../src/model.js';
const out = process.argv[2];
if (!out) throw Error('Usage: node research/hidden-valley/export-reference.mjs /absolute/output');
fs.mkdirSync(out, { recursive: true });
const meta = JSON.parse(fs.readFileSync(new URL('../../public/data/meili.json', import.meta.url)));
const raw = fs.readFileSync(new URL('../../public/data/meili.u16', import.meta.url));
const model = makeModel(meta, new Uint16Array(raw.buffer, raw.byteOffset, raw.length / 2));
// Conventional lookAt basis, independently assembled with cross products.
const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const normalize = a => a.map(v=>v/Math.hypot(...a));
const dot = (a,b) => a.reduce((s,v,i)=>s+v*b[i],0);
const forward = normalize([model.dir[0],Math.tan(CONFIG.pitch*Math.PI/180),model.dir[1]]);
const right = normalize(cross(forward,[0,1,0]));
const up = cross(right,forward);
const project = p => {
  const v = [p[0],p[1]-model.eye,p[2]], z = dot(v,forward);
  const f = 230/(2*Math.tan(CONFIG.fov/2*Math.PI/180));
  return [647+f*dot(v,right)/z,115-f*dot(v,up)/z,z];
};
const projection = [];
for (let i=0;i<meta.width*meta.height;i+=9973) {
  const p = [...model.terrain.position.slice(i*3,i*3+3)];
  if (dot([p[0],p[1]-model.eye,p[2]],forward)>100) projection.push({index:i,screen:project(p)});
}
fs.writeFileSync(path.join(out, 'application-position.f32'), Buffer.from(model.terrain.position.buffer));
fs.writeFileSync(path.join(out, 'application-reference.json'), JSON.stringify({
  ground: model.ground, eye: model.eye, peak: model.peak, distance: model.dist,
  cameraConfig: {pitchDegrees:CONFIG.pitch,verticalFovDegrees:CONFIG.fov,nearMetres:CONFIG.near,farMetres:CONFIG.far,width:1294,height:230},
  minimum: model.terrain.minimum(model.section(0)),
  section: model.section(0).map(p => [p.d, ...p.pos]),
  projection,
}, null, 2)+'\n');
console.log('Exported application reference to '+out);
