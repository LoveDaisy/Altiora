// Independent application-mesh chain; never imports Python deformation/cuts.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import { makeModel } from '../../src/model.js';
const out=process.argv[2];
if (!out || !path.isAbsolute(out)) throw Error('Usage: node research/wall-width/verify.mjs /absolute/external/output');
const root=path.resolve(import.meta.dirname,'../..');
if (path.resolve(out).startsWith(path.join(root,'research'))) throw Error('Use external output directory');
fs.mkdirSync(out,{recursive:true});
const spec=JSON.parse(fs.readFileSync(new URL('./cases.json',import.meta.url)));
const metadataRaw=fs.readFileSync(new URL('../../public/data/meili.json',import.meta.url));
assert.equal(crypto.createHash('sha256').update(metadataRaw).digest('hex'),spec.metadataSha256);
const meta=JSON.parse(metadataRaw);
const raw=fs.readFileSync(new URL('../../public/data/meili.u16',import.meta.url));
assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),spec.baselineSha256);
const model=makeModel(meta,new Uint16Array(raw.buffer,raw.byteOffset,raw.length/2));
const mesh=model.terrain, q=spec.support;
const ramp=(a,b,x)=>{const v=Math.max(0,Math.min(1,(x-a)/(b-a)));return v*v*(3-2*v);};
const side=p=>p[0]*model.dir[1]-p[2]*model.dir[0];
const weights=[], heights=model.heights;
for(let i=0;i<heights.length;i++) {
  const r=Math.floor(i/meta.width),c=i%meta.width;
  const sea=model.local(meta.lon0+c*meta.dLon,meta.lat0+r*meta.dLat,0);
  const t=sea[0]*model.dir[0]+sea[2]*model.dir[1],s=Math.abs(side(sea));
  weights.push(ramp(q.sideInner,q.sideFull,s)*(1-ramp(q.sidePlateau,q.sideOuter,s))*ramp(q.alongStart,q.alongFull,t)*(1-ramp(q.alongPlateau,q.alongEnd,t)));
}
const section=model.section(0).map(p=>[p.d,...p.pos]);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=a=>a.map(v=>v/Math.hypot(...a));
const dot=(a,b)=>a.reduce((v,x,i)=>v+x*b[i],0);
const forward=unit([model.dir[0],Math.tan(spec.camera.pitchDegrees*Math.PI/180),model.dir[1]]);
const right=unit(cross(forward,[0,1,0])),up=cross(right,forward);
const scale=spec.camera.height/(2*Math.tan(spec.camera.verticalFovDegrees*Math.PI/360));
const projection=[];
for(let i=0;i<heights.length;i+=9973) {
 const p=[...mesh.position.slice(3*i,3*i+3)];p[1]-=model.eye;
 const z=dot(p,forward);if(z<=100)continue;
 projection.push({index:i,screen:[spec.camera.width/2+scale*dot(p,right)/z,spec.camera.height/2-scale*dot(p,up)/z,z]});
}
const report={status:'passed',inputSha256:spec.baselineSha256,eyeMetres:model.eye,peak:model.peak,
  elevationDegrees:model.elevation,distanceMetres:model.dist,sectionPoints:section.length,camera:spec.camera,projection,cases:{}};
for(const [name,cfg] of Object.entries(spec.cases)) {
  const p=mesh.position.slice();
  let changed=0, maxShift=0;
  for(let i=0;i<heights.length;i++) {
    const dh=cfg.mode==='lower' ? -cfg.metres*weights[i] : cfg.mode==='raiseTo' ? Math.max(0,cfg.metres-heights[i])*weights[i] : 0;
    if (!dh) continue;
    const r=Math.floor(i/meta.width),c=i%meta.width;
    const lon=meta.lon0+c*meta.dLon,lat=meta.lat0+r*meta.dLat;
    const a=model.local(lon,lat,heights[i]),b=model.local(lon,lat,heights[i]+dh);
    for(let k=0;k<3;k++) p[3*i+k]=Math.fround(mesh.position[3*i+k]+Math.fround(b[k]-a[k]));
    if ([0,1,2].some(k=>p[3*i+k]!==mesh.position[3*i+k])) changed++;
    maxShift=Math.max(maxShift,Math.hypot(...[0,1,2].map(k=>p[3*i+k]-mesh.position[3*i+k])));
  }
  let crossingFaces=0, changedCrossingFaces=0, affectedFaces=0, margin=Infinity;
  for(let f=0;f<mesh.index.length;f+=3) {
    const ids=[...mesh.index.slice(f,f+3)];
    const s0=ids.map(i=>side(mesh.position.slice(3*i,3*i+3)));
    const s1=ids.map(i=>side(p.slice(3*i,3*i+3)));
    const cross=v=>Math.min(...v)<=0 && Math.max(...v)>=0;
    const differs=ids.some(i=>[0,1,2].some(k=>p[3*i+k]!==mesh.position[3*i+k]));
    if(cross(s0)||cross(s1)) {crossingFaces++;if(differs) changedCrossingFaces++;}
    if(differs) {affectedFaces++;margin=Math.min(margin,...s0.map(Math.abs),...s1.map(Math.abs));}
    // Same half-space for every changed face proves continuous interpolation
    // cannot touch the centre plane, including beyond summit and behind eye.
    if(differs) assert(Math.min(...s0,...s1)>0 || Math.max(...s0,...s1)<0);
  }
  assert.equal(changedCrossingFaces,0);
  fs.writeFileSync(path.join(out,`${name}.f32`),Buffer.from(p.buffer));
  report.cases[name]={changedVertices:changed,affectedFaces,crossingFaces,changedCrossingFaces,
    minAffectedFaceSideMetres:Number.isFinite(margin)?margin:null,maxVertexShiftMetres:maxShift};
}
fs.writeFileSync(path.join(out,'application-section.json'),JSON.stringify(section));
fs.writeFileSync(path.join(out,'independent-js.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report,null,2));
