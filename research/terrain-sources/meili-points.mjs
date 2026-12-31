// Read-only extraction from the actual delivered Float32 triangle mesh.
import fs from 'node:fs';
import crypto from 'node:crypto';
import { pathToFileURL } from 'node:url';
import path from 'node:path';
const root=process.argv[2] ? pathToFileURL(path.resolve(process.argv[2])+'/') : new URL('../../',import.meta.url);
const { makeModel }=await import(new URL('src/model.js',root));
const read=(p)=>fs.readFileSync(new URL(p,root));
const meta=JSON.parse(read('public/data/meili.json'));
const bytes=read('public/data/meili.u16');
if(crypto.createHash('sha256').update(bytes).digest('hex')!==meta.sha256) throw Error('meili input identity mismatch');
const model=makeModel(meta,new Uint16Array(bytes.buffer,bytes.byteOffset,bytes.length/2));
const terrain=model.terrain;
const vector=(id)=>Array.from(terrain.position.slice(id*3,id*3+3));
const vertex=(id,weight)=>({row:Math.floor(id/meta.width),col:id%meta.width,weight,height_m:model.heights[id]});
function support(pos) {
  // Locate the original material point on actual Float32 faces. Shared-edge
  // faces reduce to the same positive-weight vertices. No lon/lat resampling.
  const {index}=terrain;
  for(let face=0;face<index.length/3;face++) {
    const ids=Array.from(index.slice(face*3,face*3+3));
    const [a,b,c]=ids.map(vector);
    const x=pos[0]-a[0],z=pos[2]-a[2];
    const bx=b[0]-a[0],bz=b[2]-a[2],cx=c[0]-a[0],cz=c[2]-a[2];
    const det=bx*cz-bz*cx;
    const v=(x*cz-z*cx)/det,w=(bx*z-bz*x)/det,u=1-v-w;
    if(Math.min(u,v,w)<-1e-8) continue;
    const residual=Math.abs(u*a[1]+v*b[1]+w*c[1]-pos[1]);
    if(residual>1e-5) continue;
    const weights=[u,v,w].map(n=>Math.abs(n)<1e-8?0:n);
    return {face,residual_m:residual,vertices:ids.flatMap((id,k)=>weights[k]>0?[vertex(id,weights[k])]:[])};
  }
  throw Error('material point not found');
}
function geographic(pos) {
  const la=meta.observer.lat*Math.PI/180;
  const q=pos[1]+6371008.8;
  const north=q*Math.sin(la)-pos[2]*Math.cos(la);
  const horizontal=q*Math.cos(la)+pos[2]*Math.sin(la);
  return {lon:meta.observer.lon+Math.atan2(pos[0],horizontal)*180/Math.PI,
    lat:Math.atan2(north,Math.hypot(pos[0],horizontal))*180/Math.PI};
}
const points=[];
function add(id,p,definition,amount=0) {
  const original=p.original||p.pos;
  points.push({id,definition,amount,distance_m:p.d,original_position_m:original,
    ...geographic(original),mesh_support:support(original)});
}
const base=terrain.section(0),valley=terrain.minimum(base);
add('valley',valley,'minimum radial height on original camera-plane triangle cut');
const s99=terrain.section(.99),sight=terrain.sight(s99,terrain.atDistance(s99,valley.d));
add('fold99',sight.blocker,'limiting fold for original valley distance at 99% fill',.99);
add('first_hit99',sight.hit,'first surface hit toward original valley distance at 99% fill',.99);
const peak=terrain.sight(base,terrain.atDistance(base,model.dist));
add('near_peak_blocker',peak.blocker,'limiting original mesh surface toward model summit');
add('near_peak_first_hit',peak.hit,'first original mesh surface hit toward model summit');
const x=(meta.observer.lon-meta.lon0)/meta.dLon,y=(meta.observer.lat-meta.lat0)/meta.dLat;
const c=Math.floor(x),r=Math.floor(y),u=x-c,v=y-r;
const cell=u+v<=1?[[r,c,1-u-v],[r,c+1,u],[r+1,c,v]]:
  [[r+1,c+1,u+v-1],[r+1,c,1-u],[r,c+1,1-v]];
points.unshift({id:'eye',definition:'model.sample observer ground: degree-space triangular interpolation',...meta.observer,
  ground_m:model.ground,mesh_support:{vertices:cell.map(([rr,cc,w])=>vertex(rr*meta.width+cc,w))}});
points.push({id:'summit',definition:'retained native sample named by public/data/meili.json',...meta.summit,
  mesh_support:{vertices:[vertex(meta.summit.row*meta.width+meta.summit.col,1)]}});
console.log(JSON.stringify({points,grid_sha256:meta.sha256,source_window:meta.sourceWindow,
  source_stride:2,peak_clearance_deg:peak.clearance,valley_distance_m:valley.d},null,2));
