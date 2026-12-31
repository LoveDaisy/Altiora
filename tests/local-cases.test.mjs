import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createHash } from "node:crypto";
import { makeModel } from "../src/model.js";
import { localCases, localTerrain, sectionMetrics } from "../src/local-cases.js";
const read = (file) => fs.readFileSync(new URL(file, import.meta.url));
const json = (file) => JSON.parse(read(file));
const meta = json("../public/data/meili.json");
const buf = read("../public/data/meili.u16");
const model = makeModel(meta, new Uint16Array(buf.buffer, buf.byteOffset, buf.length / 2));
const reference = json("../research/hidden-valley/evidence/results.json");
const manifest = json("../research/hidden-valley/evidence-manifest.json");
const close = (actual, expected, tolerance, label) => assert.ok(Math.abs(actual - expected) < tolerance,
  `${label}: actual ${actual}, independent ${expected}, tolerance ${tolerance}`);

test("source and original independent evidence still match their recorded hashes", () => {
  assert.equal(createHash("sha256").update(buf).digest("hex"), reference.sourceSha256);
  assert.equal(reference.sourceSha256, manifest.sourceDataSha256);
  for (const [name, record] of Object.entries(manifest.files)) {
    const bytes = read(`../research/hidden-valley/${name}`);
    assert.equal(bytes.length, record.bytes, name);
    assert.equal(createHash("sha256").update(bytes).digest("hex"), record.sha256, name);
  }
});

test("all fixed endpoints match the independent Python sections, relief and positive-gap area", () => {
  const baseline = sectionMetrics(model, model.terrain, model.section(0));
  for (const [key, value] of Object.entries(baseline))
    close(value, reference.cases.baseline[key], key.includes("area") ? 0.1 : 0.002, `baseline ${key}`);
  for (const name of Object.keys(localCases)) {
    const terrain = localTerrain(model, name), points = terrain.section(1);
    const result = sectionMetrics(model, terrain, points), expected = reference.cases[name];
    for (const [key, value] of Object.entries(result))
      close(value, expected[key], key.includes("area") ? 0.1 : 0.002, `${name} ${key}`);
    close(terrain.atDistance(points, reference.fixedOriginalValleyDistance).filled,
      expected.fixedValleyHeight, 0.002, `${name} fixed valley`);
    const reliefDelta = result.peakValleyRelief - baseline.peakValleyRelief;
    const areaDelta = result.areaBelowEyeSummitLine - baseline.areaBelowEyeSummitLine;
    close(reliefDelta, expected.peakValleyRelief - reference.cases.baseline.peakValleyRelief, 0.002, `${name} relief increment`);
    close(areaDelta, expected.areaBelowEyeSummitLine - reference.cases.baseline.areaBelowEyeSummitLine, 0.1, `${name} area increment`);
    assert.equal(Math.sign(areaDelta), name === "hidden_dig" ? 1 : -1);
    assert.ok(Math.abs(areaDelta) > 1e5 && Math.abs(areaDelta) < 3.5e5);
    if (name === "hidden_dig") assert.ok(reliefDelta > 714 && reliefDelta < 716);
    if (name.startsWith("visible")) close(reliefDelta, 0, 0.002, "visible patch leaves valley relief unchanged");
    assert.deepEqual(terrain.section(0), model.section(0), "zero deformation equals original section");
    let changed = 0;
    for (let i = 0; i < terrain.position.length; i += 3) {
      if (terrain.delta[i] || terrain.delta[i+1] || terrain.delta[i+2]) changed++;
    }
    assert.equal(changed, expected.actualChangedVertices, name);
    assert.deepEqual(terrain.position, model.terrain.position);
    assert.deepEqual(terrain.index, model.terrain.index);
    const summitIndex = (meta.summit.row * meta.width + meta.summit.col) * 3;
    assert.deepEqual(Array.from(terrain.delta.slice(summitIndex, summitIndex + 3)), [0,0,0]);
  }
});
