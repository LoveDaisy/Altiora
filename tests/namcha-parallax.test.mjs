import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { namchaGzipTransport } from '../src/namcha/gzip-transport.mjs';
import { loadParallaxMetadata } from '../src/namcha/parallax-metadata.js';
const data=JSON.parse(fs.readFileSync(new URL('../public/namcha-track/track.json',import.meta.url)));
const independent=JSON.parse(fs.readFileSync(new URL('../public/namcha-track/independent.json',import.meta.url)));
const rad=Math.PI/180,R=6371008.8;
const close=(a,b,t)=>assert.ok(Math.abs(a-b)<t,`${a} != ${b}`);
function groundDistance(a,b){const p=a.lat*rad,q=b.lat*rad,dlat=q-p,dlon=(b.lon-a.lon)*rad;return 2*R*Math.asin(Math.sqrt(Math.sin(dlat/2)**2+Math.cos(p)*Math.cos(q)*Math.sin(dlon/2)**2));}

test('parallax metadata accepts only the reviewed original bytes, including before JSON parsing',async()=>{
 const bytes=fs.readFileSync(new URL('../public/namcha-track/track.json',import.meta.url));
 const load=body=>loadParallaxMetadata({fetcher:async(url,options)=>{
  assert.equal(url,'/namcha-track/track.json');assert.equal(options.cache,'no-store');
  return new Response(body,{status:200});
 }});
 assert.deepEqual(await load(bytes),data);
 const missing=structuredClone(data);delete missing.stations[6].points.far_front_B10.los.visible;
 for(const changed of [JSON.stringify(missing),JSON.stringify(data),Buffer.concat([bytes,Buffer.from('\n')]),'{']){
  await assert.rejects(load(changed),/眼位清单校验失败/);
 }
 await assert.rejects(loadParallaxMetadata({fetcher:async()=>new Response('unavailable',{status:503})}),/清单 HTTP 503/);
 // A previous failure must not poison a subsequent valid attempt.
 assert.deepEqual(await load(bytes),data);
});

test('all finite frames preserve geographic identity, metric spacing and independently reconstruct first-hit angles',()=>{
 assert.equal(data.stations.length,13);assert.equal(data.controls.length,1);
 for(const s of [...data.stations,...data.controls]){
  close(groundDistance(data.stations[0],s),s.distance_from_A_m,1e-5);
  close(s.ground_m+s.eye_m,s.eye_absolute_m,1e-9);
  for(const [name,point]of Object.entries(s.points)){const ref=independent.checks.find(v=>v.station===s.id&&v.target===name);assert.ok(ref);assert.equal(point.los.visible,ref.sphere.visible);assert.equal(point.los.visible,ref.WGS84.visible);close(point.elevation_deg,ref.sphere.target_angle_deg,1e-6);}
  for(const [a,hit]of Object.entries(s.first_hits)){
   if(!hit)continue;
   close(groundDistance(s,hit),hit.distance_m,1e-5);
   const theta=hit.distance_m/R,u=(R+hit.height_m)*Math.cos(theta)-(R+s.eye_absolute_m),v=(R+hit.height_m)*Math.sin(theta);
   close(Math.atan2(u,v)/rad,Number(a),1e-5);
  }
 }
 assert.ok(data.stations.every((s,i)=>s.eye_m===2&&(!i||s.distance_from_A_m>data.stations[i-1].distance_from_A_m)));
 assert.equal(data.stations[5].points.far_front_B10.los.visible,false);
 assert.equal(data.stations[6].points.far_front_B10.los.visible,true);
 close(data.stations[6].first_hits['9'].distance_m,160.99183768,1e-6);
 close(data.stations[6].first_hits['10'].distance_m,25219.653571,1e-6);
 const raised=data.controls[0];assert.equal(raised.kind,'hypothetical_raised_eye');close(raised.eye_absolute_m,data.stations[12].eye_absolute_m,1e-9);assert.equal(raised.points.far_front_B10.los.visible,true);
});

test('gzip transport changes only Namcha fingerprinted object headers in dev and production',()=>{
 for(const hook of ['configureServer','configurePreviewServer']){
  let middleware;const result=namchaGzipTransport()[hook]({middlewares:{use(fn){middleware=fn;return()=>assert.fail('must not return middleware as a post hook');}}});assert.equal(result,undefined);
  for(const [url,match]of [['/namcha/max_line.bin.gz',true],['/namcha/max_stencil.bin.gz',true],['/namcha-track/s06.bin.gz?test=1',true],['/namcha-track/A_raised_to_B_eye.bin.gz',true],['/data/meili.bin.gz',false],['/gongga/terrain.bin.gz',false],['/namcha-track/track.json',false],['/namcha/map.bin.gz',false]]){
   const headers={};let next=false;middleware({url},{setHeader(k,v){headers[k]=v;}},()=>next=true);assert.equal(next,true);
   assert.deepEqual(headers,match?{'Content-Encoding':'identity','Content-Type':'application/gzip'}:{});
  }
 }
});
