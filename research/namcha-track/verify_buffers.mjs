// Real consumer compatibility: canonical scene decoder/color/picker, lazy loader.
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {decode, pick, color} from '../../src/namcha/model.js';
import {loadSurface} from '../../public/namcha-track/load.mjs';
import assert from 'node:assert/strict';

const root = fileURLToPath(new URL('../../', import.meta.url));
const track = JSON.parse(await readFile(root + 'public/namcha-track/track.json'));
let requests = 0;
const fetcher = async url => {
  requests++;
  return new Response(await readFile(root + 'public' + url));
};
for (const s of [...track.stations, ...track.controls]) {
  const b = await loadSurface(s, decode, {fetcher});
  assert.equal(b.cols, 1201);
  for (const col of [0, 600, 800, 1200]) {
    const j = b.offsets[col + 1] - 1;
    const angle = b.low + b.top[j] * b.quantum - b.quantum / 2;
    const p = pick(b, col, angle);
    assert.equal(p.distance_m, b.distance[j]);
    assert.equal(p.height_m, b.height[j]);
    assert.equal(color(p.height_m, b.light[j], p.distance_m).length, 3);
  }
}
const corrupted = async url => {
  const bytes = new Uint8Array(await readFile(root + 'public' + url));
  bytes[bytes.length - 1] ^= 1;
  return new Response(bytes);
};
await assert.rejects(loadSurface(track.stations[0], decode, {fetcher: corrupted}), /identity mismatch/);
console.log(JSON.stringify({passed: true, decodedSurfaces: 14, representativePicks: 56,
  oneRequestPerSurface: requests === 14, corruptedSurfaceRejected: true}));
