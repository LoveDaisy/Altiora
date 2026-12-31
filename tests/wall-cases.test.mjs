import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import * as THREE from 'three';
import { makeModel, DEG } from '../src/model.js';
import { wallTerrain, wallData, wallSpec, directionPoint, envelopeAt, saddleGap } from '../src/wall-cases.js';
const hash=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const raw=fs.readFileSync(new URL('../public/data/meili.u16',import.meta.url));
const metaRaw=fs.readFileSync(new URL('../public/data/meili.json',import.meta.url));
const model=makeModel(JSON.parse(metaRaw),new Uint16Array(raw.buffer,raw.byteOffset,raw.byteLength/2));

test('wall presets pin inputs and current analytic sources; all reachable inputs have exact interval identities',()=>{
  assert.equal(hash(raw),wallSpec.baselineSha256);assert.equal(hash(metaRaw),wallSpec.metadataSha256);
  for(const [file,digest] of Object.entries(wallData.sourceSha256)) assert.equal(hash(fs.readFileSync(new URL('../research/wall-width/'+file,import.meta.url))),digest,file);
  for(const record of Object.values(wallData.cases)){
    assert.deepEqual(record.levels.map(r=>r.q),wallData.levels);
    for(const r of record.levels){
      const iv=r.intervalsDegrees;
      assert.ok(iv.every(([a,b],i)=>a<b&&a>=-30&&b<=30&&(!i||a>iv[i-1][1])));
      assert.ok(Math.abs(iv.reduce((s,[a,b])=>s+b-a,0)-r.totalDegrees)<1e-10);
      const centre=iv.find(([a,b])=>a<=0&&b>=0);assert.deepEqual(centre,r.centreIntervalDegrees);
      assert.ok(Math.abs(centre[1]-centre[0]-r.connectedDegrees)<1e-10);
    }
  }
  const wall=wallData.cases.wall.levels.find(r=>r.q===.870);
  assert.ok(Math.abs(wall.connectedDegrees-25.250090)<1e-6);
  assert.ok(wall.intervalsDegrees[1][0]-wall.intervalsDegrees[0][1]>.0013);
});

test('all UI endpoint vertices match independent Python Float32 mesh fingerprints; full centre plane protected',()=>{
  const baseline=model.terrain,section=model.section(0);
  for(const name of ['real','narrow','wall']){
    const terrain=wallTerrain(model,name),positions=new Float32Array(terrain.position.length);
    for(let i=0;i<positions.length;i++) positions[i]=terrain.position[i]+terrain.delta[i];
    assert.equal(hash(Buffer.from(positions.buffer)),wallData.cases[name].vertexSha256,name);
    assert.deepEqual(terrain.section(1),section);
    const side=(arr,i)=>arr[i*3]*model.dir[1]-arr[i*3+2]*model.dir[0];
    for(let f=0;f<baseline.index.length;f+=3){
      const ids=baseline.index.subarray(f,f+3),before=Array.from(ids,i=>side(baseline.position,i));
      const changed=Array.from(ids).some(i=>[0,1,2].some(k=>positions[i*3+k]!==baseline.position[i*3+k]));
      if(changed){const after=Array.from(ids,i=>side(positions,i));assert.ok([...before,...after].every(s=>s>0)||[...before,...after].every(s=>s<0));}
    }
  }
});

test('equal-elevation arc projects through actual perspective, independent pinhole basis; local curve retains saddle',()=>{
  const pitch=wallSpec.camera.pitchDegrees*DEG,fov=wallSpec.camera.verticalFovDegrees;
  const camera=new THREE.PerspectiveCamera(fov,2,.5,90000);
  camera.position.set(0,model.eye,0);camera.lookAt(model.dir[0]*1000,model.eye+Math.tan(pitch)*1000,model.dir[1]*1000);camera.updateMatrixWorld();
  for(const theta of [-30,-13.958153,0,2.479139,30])for(const alpha of [7.24,8.28,9.52]){
    const p=new THREE.Vector3(...directionPoint(model,theta,alpha)).project(camera);
    const d=Math.cos(theta*DEG),x=Math.sin(theta*DEG),y=Math.tan(alpha*DEG),depth=d*Math.cos(pitch)+y*Math.sin(pitch),scale=Math.tan(fov*DEG/2);
    assert.ok(Math.abs(p.x-x/depth/scale/2)<1e-10);assert.ok(Math.abs(p.y-(y*Math.cos(pitch)-d*Math.sin(pitch))/depth/scale)<1e-10);
  }
  for(const name of ['real','wall']){
    const {saddle:s,localEnvelope:e}=wallData.cases[name];assert.ok(e.every((p,i)=>!i||p[0]>e[i-1][0]));
    assert.ok(Math.abs(envelopeAt(e,s.azimuthDegrees)-s.elevationDegrees)<1e-8);
  }
});


test('post-saddle zoom contains both exact roots and passing neighbours; .870 stays fine',()=>{
  for(const [name,qs] of [['real',[.761,.762]],['wall',[.870,.871]]]) for(const q of qs){
    const c=wallData.cases[name],row=c.levels.find(r=>r.q===q),gap=saddleGap(row,c.saddle.azimuthDegrees);
    const [left,right]=row.zoomBoundsDegrees;
    assert.ok(left<gap[0]&&gap[1]<right,`${name} ${q}: both roots inside`);
    for(const a of gap) assert.ok(Math.abs(envelopeAt(c.localEnvelope,a)-row.elevationDegrees)<1e-8,'exact root lies on analytic envelope');
    assert.ok(envelopeAt(c.localEnvelope,(left+gap[0])/2)>row.elevationDegrees);
    assert.ok(envelopeAt(c.localEnvelope,(right+gap[1])/2)>row.elevationDegrees);
    if(name==='wall'&&q===.870) assert.ok(Math.abs(right-left-.024)<1e-10);
  }
});
