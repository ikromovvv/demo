const assert = require("node:assert/strict");
const { test } = require("node:test");
const {
  applyPreset, makePreset, presetName, presetStorageKey, readPresets, samePresetName, writePresets,
} = require("../lib/montagePresets.ts");

const options = {
  quality: "1440p", fps: 120, format: "4:3", template: "classic",
  hud: true, broadcast_hud: false, beat: true, shake: true, freeze: false, xray: false,
  priority: "fast", weapon: "awp", victim_pov: true, slowmo: true,
  token: "ignored", quote: "ignored", rounds: [1, 5], match_id: 12,
};

test("montage presets use independent account and server storage keys", () => {
  assert.equal(presetStorageKey(null, "/api/v1"), null);
  assert.equal(presetStorageKey(0, "/api/v1"), null);
  assert.notEqual(presetStorageKey(41, "/api/v1"), presetStorageKey(42, "/api/v1"));
  assert.notEqual(presetStorageKey(41, "/api/v1"), presetStorageKey(41, "https://staging.example/api/v1"));
});

test("names are normalized, bounded and compared case-insensitively", () => {
  assert.equal(presetName(" CAFE\u0301   Clip "), "CAFÉ Clip");
  assert.ok(samePresetName("CAFÉ Clip", "café clip"));
  assert.equal(presetName(" "), null);
  assert.equal(presetName("x".repeat(25)), null);
  assert.equal(presetName("Silent\u202Eoverride"), null);
});

test("only supported settings are persisted and locked formats and HUD modes normalize", () => {
  const preset = makePreset("Social", { ...options, template: "hype", broadcast_hud: true });
  assert.deepEqual(preset.options, {
    quality: "1440p", fps: 120, format: "9:16", template: "hype",
    hud: false, broadcast_hud: true, beat: true, shake: true, freeze: false, xray: false,
  });
  assert.equal(makePreset("Square", { ...options, template: "square" }).options.format, "1:1");
  assert.deepEqual(readPresets(writePresets([preset])), [preset]);

  const current = {
    ...options, quality: "720p", fps: 60, priority: "economy", weapon: "m4a1",
    victim_pov: false, slowmo: false, rounds: [2], match_id: 33,
  };
  const applied = applyPreset(current, preset);
  assert.deepEqual(applied, {
    ...current, ...preset.options,
    priority: "economy", weapon: "m4a1", victim_pov: false, slowmo: false, rounds: [2], match_id: 33,
  });
});

test("malformed, legacy and oversized payloads are ignored, with version one rows validated individually", () => {
  const entry = makePreset("Good", options);
  for (const raw of [null, "broken", "{}", JSON.stringify([entry]), JSON.stringify({ version: 0, presets: [entry] }), " ".repeat(9000)]) {
    assert.deepEqual(readPresets(raw), []);
  }
  const older = { name: "Older", options: { ...options, template: undefined } };
  const invalid = { name: "4K", options: { ...options, quality: "2160p" } };
  const names = ["good", "Two", "Three", "Four", "Five", "Six"];
  const stored = JSON.stringify({ version: 1, presets: [null, 1, older, invalid, entry, ...names.map((name) => ({ name, options }))] });
  const results = readPresets(stored);
  assert.deepEqual(results.map(({ name }) => name), ["Good", "Two", "Three", "Four", "Five"]);
  assert.deepEqual(results[1].options, entry.options);
});

test("delayed startup profile keeps the open draft while a real session change resets it and ignores stale profiles", async () => {
  const { accountSession } = require("../lib/accountSession.ts");
  let token = "old";
  let sessionEpoch = 0;
  let current;
  const requests = [];
  const session = accountSession(
    () => token,
    () => new Promise((resolve) => requests.push(resolve)),
    (profile) => { current = profile; },
    () => { sessionEpoch++; },
  );
  session.refresh();
  assert.equal(current, null);
  assert.equal(sessionEpoch, 0);
  session.refresh();
  assert.equal(requests.length, 1);
  requests[0]({ id: 1 });
  await Promise.resolve();
  assert.deepEqual(current, { id: 1 });
  assert.equal(sessionEpoch, 0);

  token = "refresh";
  session.refresh();
  token = "new";
  session.refresh();
  assert.equal(current, null);
  assert.equal(sessionEpoch, 2);
  requests[1]({ id: 1 });
  await Promise.resolve();
  assert.equal(current, null);
  requests[2]({ id: 2 });
  await Promise.resolve();
  assert.deepEqual(current, { id: 2 });

  token = null;
  session.refresh();
  assert.equal(current, null);
  assert.equal(sessionEpoch, 3);
  const source = require("node:fs").readFileSync(require("node:path").join(__dirname, "../components/ClipDialog.tsx"), "utf8");
  assert.match(source, /<ClipStudio key=\{sessionEpoch\}/);
  assert.match(source, /<MontagePresets key=\{storageKey\}/);
});
