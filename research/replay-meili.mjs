// Short read-only replay through the delivered application's geometry.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=pathToFileURL(path.resolve(process.argv[2])+'/');
const {makeModel}=await import(new URL('src/model.js',root));
const meta=JSON.parse(fs.readFileSync(new URL('public/data/meili.json',root)));
const bytes=fs.readFileSync(new URL('public/data/meili.u16',root));
const model=makeModel(meta,new Uint16Array(bytes.buffer,bytes.byteOffset,bytes.length/2));
const t=model.terrain,base=t.section(0),valley=t.minimum(base);
const brief=r=>({visible:r.visible,clearance_deg:r.clearance,hit_m:r.hit.d,blocker_m:r.blocker.d});
const fills=[0,.5,.99,.9996,1].map(amount=>{
  const r=t.assess(amount,valley.d);
  return {amount,...brief(r),rounding_sensitive:r.roundingSensitive,
    alternatives:r.alternatives.map(a=>({arithmetic:a.arithmetic,...brief(a)}))};
});
console.log(JSON.stringify({valley_m:valley.d,valley_height_m:valley.filled,
  summit_elevation_deg:model.elevation,peak:brief(t.sight(base,t.atDistance(base,model.dist))),fills}));
