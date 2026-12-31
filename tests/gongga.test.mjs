import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import zlib from 'node:zlib';
import { decodeTerrain, sampleTerrain, VIEWS, marginText, profileFrame, centreReading } from '../src/gongga/model.js';

const root = new URL('../',import.meta.url);
const read = p=>fs.readFileSync(new URL(p,root));
const sha = bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const scene = JSON.parse(read('public/gongga/scene.json'));
const stations = scene.stations;
const oldRows = read('research/gongga/transect.csv').toString().trim().split(/\r?\n/).map(r=>r.split(','));
const keys = oldRows.shift();
const prior = oldRows.map(r=>Object.fromEntries(keys.map((k,i)=>[k,Number(r[i])])));
const load = s=>JSON.parse(read('public/gongga/'+s.detail_file));
const decode = s=>{const b=zlib.gunzipSync(read('public/gongga/'+s.terrain_file));return decodeTerrain(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));};

test('Pinned original identities and scene provenance refer to the submitted data',()=>{
  assert.equal(scene.source_manifest_sha256,sha(read('research/gongga/data-manifest.json')));
  assert.equal(scene.transect_sha256,sha(read('research/gongga/transect.csv')));
  assert.equal(scene.builder_sha256,sha(read('scripts/gongga/build_scene.py')));
  assert.deepEqual(scene.sources,JSON.parse(read('research/gongga/data-manifest.json')));
});

test('All 31 discrete stations preserve the independently retained research numbers and hashes',()=>{
  assert.equal(stations.length,31);
  stations.forEach((s,i)=>{
    assert.equal(s.offset_m,-300+i*25);
    for(const k of keys) assert.ok(Math.abs(s[k]-prior[i][k])<1e-7,`${s.offset_m} ${k}`);
    const detailBytes=read('public/gongga/'+s.detail_file), terrainBytes=read('public/gongga/'+s.terrain_file);
    assert.equal(sha(detailBytes),s.detail_sha256);assert.equal(sha(terrainBytes),s.terrain_sha256);
    const d=load(s),t=decode(s),c=d.contours[512];
    assert.ok(Math.abs(c[1]-s.control_elevation_deg)<1e-6);
    assert.ok(Math.abs(c[3]-s.control_distance_m)<1e-3);
    const centreProfile=d.profile.find(p=>Math.abs(p[0]-s.control_distance_m)<.001);
    assert.ok(centreProfile);assert.ok(Math.abs(centreProfile[1]-s.control_ground_m)<.001);
    // The uppermost central raster edge is the nearest visible skyline, within the quantization.
    const top=t.low+t.tops[t.indices[513]-1]*t.quantum;
    assert.ok(Math.abs(top-Math.min(10,Math.max(c[1],c[2]))) <= .00201);
  });
});

test('A exposes DSM near-side mass while the highest DSM point remains self-occluded',()=>{
  const s=stations.find(s=>s.offset_m===0), d=load(s),t=decode(s),c=d.contours[512];
  assert.ok(s.foreground_margin_deg>0);assert.ok(d.dem_target.strict_margin_deg<0);
  assert.ok(c[2]>c[1]);
  const exposed=sampleTerrain(t,0,(c[1]+c[2])/2);
  assert.ok(exposed.mass);assert.ok(exposed.distance>45000);
  assert.equal(sampleTerrain(t,0,s.summit_elevation_deg),null);
  assert.ok(scene.target.height_m-scene.target.dem_m>71);
});

test('West / far ridge / near slope transitions preserve real occlusion and independent geometry',()=>{
  for(const offset of [-100,0,175,200,300]) {
    const s=stations.find(s=>s.offset_m===offset),d=load(s),t=decode(s);
    assert.equal(d.ray_k0.strict_margin_deg>0,d.ecef_k0.min_clearance_m>0);
    if(offset===-100) assert.ok(s.control_distance_m>12000&&s.control_distance_m<12500&&s.foreground_margin_deg<0);
    if(offset===0) assert.ok(s.control_distance_m>26000&&s.control_distance_m<27000);
    if(offset===175) assert.ok(s.foreground_margin_deg>0&&s.control_distance_m>26000);
    if(offset===200||offset===300) {
      assert.ok(s.foreground_margin_deg<0&&s.control_distance_m<50);
      for(const az of [-3,0,3]) for(const el of [5.1,7,8.9]) {
        const p=sampleTerrain(t,az,el);assert.ok(p&&!p.mass&&p.distance<100,`${offset}, ${az}, ${el}`);
      }
    }
  }
});

test('Same comparison scales, signed margin and a closed decoder',()=>{
  assert.equal((VIEWS.overview.right-VIEWS.overview.left)/(VIEWS.overview.top-VIEWS.overview.bottom),2);
  assert.equal((VIEWS.detail.right-VIEWS.detail.left)/(VIEWS.detail.top-VIEWS.detail.bottom),1);
  assert.equal(marginText(-39.946),'−39.946°');assert.equal(marginText(.2318),'+13.91′');
  assert.throws(()=>decodeTerrain(new ArrayBuffer(36)));
});


test('Every plotted profile sample, eye and target ray fit the axes at all 31 stations',()=>{
  for(const station of stations) {
    const s=load(station),f=profileFrame(s);
    assert.ok(f.minZ<f.maxZ);
    for(const [distance,height] of s.profile.filter(p=>p[0]<=f.maxD)) {
      assert.ok(height>=f.minZ && height<=f.maxZ,`${s.offset_m}: ${distance} m / ${height} outside ${f.minZ}–${f.maxZ}`);
    }
    for(const d of [0,f.maxD])assert.ok(f.sight(d)>=f.minZ && f.sight(d)<=f.maxZ);
    assert.ok(s.ground_m+2>=f.minZ && s.ground_m+2<=f.maxZ);
    assert.ok(s.control_ground_m>=f.minZ && s.control_ground_m<=f.maxZ);
    if([200,225].includes(s.offset_m)) {
      // Independent regression anchor: these downslopes fall below the old eye-only lower bound.
      assert.ok(Math.min(...f.data.map(p=>p[1]))<Math.floor((s.ground_m-10)/20)*20);
      assert.ok(f.minZ<=Math.min(...f.data.map(p=>p[1])));
      assert.equal(f.maxD,200);
    }
  }
});

test('Central visible surface is never confused with the adopted summit point margin',()=>{
  for(const station of stations) {
    const s=load(station),r=centreReading(s),[,front,surface]=s.contours[512];
    assert.ok(Math.abs(r.exposedMinutes-Math.max(0,surface-front)*60)<1e-9);
    assert.equal(r.pointMargin,s.foreground_margin_deg);
    if([-100,200,225,300].includes(s.offset_m))assert.equal(r.exposedMinutes,0);
    if(s.offset_m===0){assert.ok(Math.abs(r.exposedMinutes-9.128532)<1e-6);assert.ok(Math.abs(r.pointMargin*60-13.905693)<1e-5);}
  }
});
