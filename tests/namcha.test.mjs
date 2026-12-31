import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import zlib from 'node:zlib';import crypto from 'node:crypto';
import {decode,elevation,angleY,pick,R} from '../src/namcha/model.js';
const root=new URL('../public/namcha/',import.meta.url),read=n=>fs.readFileSync(new URL(n,root)),json=n=>JSON.parse(read(n)),scene=json('scene.json');const sha=b=>crypto.createHash('sha256').update(b).digest('hex');const close=(a,b,e=1e-5)=>assert.ok(Math.abs(a-b)<e,`${a} ≠ ${b}`);
const cases=JSON.parse(fs.readFileSync(new URL('../research/namcha/results/cases.json',import.meta.url)));
function surface(n){const b=zlib.gunzipSync(read(n));return decode(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));}

test('pinned inputs and all delivery products have externally recorded identity',()=>{
 const lock=JSON.parse(fs.readFileSync(new URL('../scripts/namcha/sources.json',import.meta.url)));assert.deepEqual(scene.sources,lock.sources);assert.equal(scene.target.height_m,7354.8857421875);assert.equal(scene.builder_sha256,sha(fs.readFileSync(new URL('../scripts/namcha/build_scene.py',import.meta.url))));
 for(const name of ['map','curves','independent'])assert.equal(sha(read(name+(name==='map'?'.bin.gz':'.json'))),scene[name+'_sha256']);
 for(const st of scene.stations){assert.equal(sha(read(st.surface_file)),st.surface_sha256);assert.equal(read(st.surface_file).length,st.surface_bytes);assert.equal(sha(read(st.id+'.json')),st.detail_sha256);}
});
test('six eyes match read-only research by coordinates, height, full-ray classification and stencil order',()=>{
 const independent=json('independent.json');
 for(const st of scene.stations){const v=json(st.id+'.json'),ref=st.id==='north30'?cases.max_line.stencil_trials[1]:cases[st.id];for(const k of ['lon','lat','distance_m','ground_m','drop_m','min_clearance_m','central_clearance_m'])close(v[k],ref[k]);assert.equal(v.visible,ref.visible);assert.equal(v.eye_m,st.id==='north30'?1:2);close(scene.target.height_m-v.ground_m,v.drop_m);if(st.id!=='north30'){assert.deepEqual(v.stencil_trials,ref.stencil_trials);assert.equal(independent[st.id].visible,v.visible);for(const [i,t]of v.stencil_trials.entries()){const ind=independent[st.id].stencil_trials[i];assert.equal(ind.primary_visible,t.visible);assert.equal(ind.visible,t.visible);close(ind.lon,t.lon);close(ind.lat,t.lat);assert.equal(ind.offset_bearing_deg,t.offset_bearing_deg);}}
 }
 assert.equal(json('max_stencil.json').stencil_trials.length,9);assert.equal(json('max_line.json').stencil_trials.length,2);
});
test('independent observer-frame sphere projection verifies angles and profile signs',()=>{
 // Coordinates built in observer ENU, without model.elevation or primary target-frame slope.
 for(const st of scene.stations){const v=json(st.id+'.json'),E=v.ground_m+v.eye_m,H=scene.target.height_m,D=v.distance_m;
 const target=[(R+H)*Math.sin(D/R),(R+H)*Math.cos(D/R)-(R+E)];const a=Math.atan2(target[1],target[0])*180/Math.PI;close(a,v.target_angle_deg,1e-10);close(elevation(D,H,E),a,1e-10);
 let min=Infinity;for(const [s,h]of v.profile){if(s<1e-4||s>D-1e-4)continue;const x=(R+h)*Math.sin(s/R),z=(R+h)*Math.cos(s/R)-(R+E);min=Math.min(min,x*target[1]/target[0]-z);}
 assert.equal(min>=-1e-5,v.visible);close((angleY(5,900,400)-angleY(10,900,400))/900,5/60,1e-12);
 }
});
test('surface runs are ordered, bounded and pick the rendered center at the same angular scale',()=>{
 for(const st of scene.stations){const s=surface(st.surface_file),v=json(st.id+'.json');assert.equal(s.cols,1201);assert.equal(s.offsets[s.cols],s.count);close(s.quantum,.012,1e-8);
 for(let col=0;col<s.cols;col++){let last=0;assert.ok(s.offsets[col+1]>=s.offsets[col]);for(let j=s.offsets[col];j<s.offsets[col+1];j++){assert.ok(s.top[j]>last);last=s.top[j];assert.ok(last<=4000);assert.ok(s.distance[j]>0&&s.distance[j]<=45000);assert.ok(s.height[j]>0&&s.height[j]<8000);}}
 const end=s.offsets[601]-1;close(s.low+s.top[end]*s.quantum,v.central_skyline_deg,.0121);const p=pick(s,600,Math.min(v.target_angle_deg-1,v.central_skyline_deg-1));assert.ok(p);assert.equal(p.offset_deg,0);assert.ok(pick(s,600,35)===null||v.central_skyline_deg>35);
 }
});
test('cumulative records are exactly the envelope of discrete bands; negative eyes stay outside optimization',()=>{
 const curves=json('curves.json');assert.equal(curves.length,39);for(const kind of ['line','stencil']){let best=-Infinity;for(const [i,c]of curves.entries()){assert.equal(c.band_start_km,i+1);assert.equal(c.band_end_km,i+2);if(c[kind]){best=Math.max(best,c[kind].drop_m);assert.equal(c[kind].visible,true);assert.ok(c[kind].distance_m<=(i+2)*1000+1e-4);assert.ok(c[kind].distance_m>=(i+1)*1000-1e-4);}close(c['radius_'+kind].drop_m,best);}}
 assert.equal(json('terrain_low_40km.json').visible,false);assert.equal(json('legacy_false.json').visible,false);assert.equal(json('north30.json').visible,false);
 const line=json('max_line.json'),nine=json('max_stencil.json');close(line.drop_m-nine.drop_m,15.235269440668);assert.ok(cases.legacy_false.ignore_500m_visible);
});
test('DSM context grid is small, finite, local and shares source geometry',()=>{
 const b=zlib.gunzipSync(read('map.bin.gz')),v=new DataView(b.buffer,b.byteOffset,b.byteLength);const w=v.getUint32(0,true),h=v.getUint32(4,true);assert.equal(b.length,40+w*h*3);assert.equal(w,351);assert.equal(h,321);close(v.getFloat64(8,true),94.85);close(v.getFloat64(32,true),29.8);
});

test('near-eye run picking discloses an interval and a representative, not an exact intersection',()=>{
 const s=surface('west_8_12km.bin.gz'),a=pick(s,1110,2),b=pick(s,1110,9);
 assert.equal(a.distance_m,5);assert.equal(b.distance_m,5);assert.equal(a.height_m,b.height_m);
 assert.equal(a.angle_deg,2);assert.equal(b.angle_deg,9);assert.deepEqual(a.interval_deg,b.interval_deg);
 assert.ok(a.interval_deg[0]<=2&&a.interval_deg[1]>=9);
});
