import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {gunzipSync,gzipSync} from 'node:zlib';
import {digest,verifiedBinary,verifiedJson,validateSurface} from '../src/namcha/assets.mjs';
import {decode} from '../src/namcha/model.js';
const root=new URL('../public/namcha/',import.meta.url),read=p=>fs.readFileSync(new URL(p,root)),scene=JSON.parse(read('scene.json'));
const buffer=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
test('raw aliases derive only from scene-bound original assets; both transport forms identify all eyes',async()=>{
 execFileSync(process.execPath,['scripts/namcha/derive_raw_identities.mjs','--check']);
 for(const st of scene.stations){
  const gzip=read(st.surface_file),raw=gunzipSync(gzip),d=JSON.parse(read(st.id+'.json'));
  for(const bytes of [gzip,raw]){const result=await verifiedBinary(new Response(bytes),st.surface_sha256,st.surface_bytes,st.id);validateSurface(decode(result),d);}
  const wrong=read(scene.stations.find(s=>s.id!==st.id).surface_file);
  for(const bytes of [wrong,gunzipSync(wrong)])await assert.rejects(()=>verifiedBinary(new Response(bytes),st.surface_sha256,st.surface_bytes,st.id),/身份或长度/);
  const blank=Buffer.from(raw);blank.fill(0,24,24+1202*4);assert.throws(()=>validateSurface(decode(buffer(blank)),d),/有效列/);
  assert.throws(()=>validateSurface(decode(buffer(raw)),{...d,central_skyline_deg:d.central_skyline_deg+1}),/天际线/);
 }
 const map=read('map.bin.gz');for(const b of [map,gunzipSync(map)])await verifiedBinary(new Response(b),scene.map_sha256,undefined,'map');
});
for(const quantum of [NaN,Infinity,-Infinity])test(`surface headers reject quantum ${quantum} with a matching gzip identity`,async()=>{
 const st=scene.stations.find(s=>s.id==='max_line'),raw=gunzipSync(read(st.surface_file)),d=JSON.parse(read(st.id+'.json'));
 raw.writeFloatLE(quantum,20);
 const gzip=gzipSync(raw),hash=await digest(buffer(gzip));
 const result=await verifiedBinary(new Response(gzip),hash,gzip.byteLength,st.id);
 assert.throws(()=>validateSurface(decode(result),d),/有效列或中心天际线/);
});
test('scene digests bind JSON bytes before parsing',async()=>{
 for(const [file,hash] of [...scene.stations.map(s=>[s.id+'.json',s.detail_sha256]),['curves.json',scene.curves_sha256],['independent.json',scene.independent_sha256]]){
  assert.deepEqual(await verifiedJson(new Response(read(file)),hash,file),JSON.parse(read(file)));
  await assert.rejects(()=>verifiedJson(new Response('{}'),hash,file),/身份或长度/);
 }
});
