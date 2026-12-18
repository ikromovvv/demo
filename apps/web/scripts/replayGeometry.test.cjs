const assert = require("node:assert/strict");
const { test } = require("node:test");
const { replayGeometryConfig, validateReplayGLB } = require("../lib/replayGeometry.ts");

function fixture(overrides = {}) {
  const value = JSON.stringify({
    asset: { version: "2.0" }, meshes: [{}], nodes: [], buffers: [{ byteLength: 4 }],
    accessors: [{count: 1}], ...overrides,
  });
  const json = Buffer.from(value.padEnd(Math.ceil(value.length / 4) * 4));
  const bytes = Buffer.alloc(20 + json.length + 12);
  bytes.writeUInt32LE(0x46546c67, 0);
  bytes.writeUInt32LE(2, 4);
  bytes.writeUInt32LE(bytes.length, 8);
  bytes.writeUInt32LE(json.length, 12);
  bytes.writeUInt32LE(0x4e4f534a, 16);
  json.copy(bytes, 20);
  bytes.writeUInt32LE(4, 20 + json.length);
  bytes.writeUInt32LE(0x004e4942, 24 + json.length);
  return Uint8Array.from(bytes).buffer;
}

test("map assets stay in their own static directory with an explicit world transform", () => {
  const valid = {file:"arena.glb", origin:[100,0,-32], unitsPerMeter:40};
  assert.deepEqual(replayGeometryConfig(valid), valid);
  for (const file of ["../arena.glb", "https://host/arena.glb", "map.gltf", "map.glb?x=1"]) {
    assert.equal(replayGeometryConfig({...valid,file}), null);
  }
  assert.equal(replayGeometryConfig({...valid,origin:[0,NaN,0]}), null);
});

test("requires a bounded self-contained untextured GLB", () => {
  assert.equal(validateReplayGLB(fixture()), true);
  assert.equal(validateReplayGLB(fixture({buffers:[{uri:"other.bin"}]})), false);
  assert.equal(validateReplayGLB(fixture({images:[{}]})), false);
  assert.equal(validateReplayGLB(fixture({accessors:[{count:300001}]})), false);
  assert.equal(validateReplayGLB(fixture().slice(0,-1)), false);
});
