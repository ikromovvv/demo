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
  const invalid = { name: "8K", options: { ...options, quality: "4320p" } };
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

test("broadcast palettes round trip and legacy presets clear prior colors", () => {
  const { withHudLanguage, hudPaletteAvailable } = require("../lib/clipOptions.ts");
  const { renderRequestErrorKey } = require("../lib/clipQueue.ts");
  const base = { ...options, broadcast_hud: true, hud: false };
  const legacy = makePreset("Classic", base);
  for (const hud_palette of ["mint", "sunset"]) {
    const draft = { ...base, hud_palette };
    const [preset] = readPresets(writePresets([makePreset("Custom", draft)]));
    assert.equal(applyPreset(base, preset).hud_palette, hud_palette);
    assert.equal("hud_palette" in applyPreset(draft, legacy), false);
    assert.equal(withHudLanguage(draft, "uz").hud_palette, hud_palette);
    assert.equal("hud_palette" in withHudLanguage({ ...draft, broadcast_hud: false }, "en"), false);
  }
  assert.equal(makePreset("Unknown", { ...base, hud_palette: "blue" }), null);
  assert.equal(hudPaletteAvailable({ hud_palette_available: "true" }), false);
  assert.equal(hudPaletteAvailable({ hud_palette_available: true }), true);
  assert.equal(renderRequestErrorKey(Object.assign(new Error(), { code: "hud_palette_unavailable" })), "hud.paletteAgent");
});

test("title presets normalize, omit blanks and clear previous branding even without a HUD", () => {
  const { readBranding, brandingAvailable } = require("../lib/montagePresets.ts");
  const { renderRequestErrorKey } = require("../lib/clipQueue.ts");
  const custom = { ...options, intro_text: " Cafe\u0301 ", outro_text: "  ", logo_text: " uz7 " };
  const [preset] = readPresets(writePresets([makePreset("Intro", custom)]));
  assert.deepEqual(readBranding(preset.options), { intro_text: "Café", logo_text: "UZ7" });
  assert.deepEqual(readBranding(applyPreset(custom, makePreset("Old", options))), {});
  assert.deepEqual(readBranding({ outro_text: "🎯".repeat(32) }), { outro_text: "🎯".repeat(32) });
  for (const intro_text of [" ".repeat(129), null, 3, "x".repeat(33), "\n", "\u2028", "\u202e", "\ud800"]) {
    assert.equal(makePreset("Bad", { ...options, intro_text }), null);
  }
  for (const logo_text of ["|", "ß", "ABCDE", "A B", 5]) assert.equal(readBranding({ logo_text }), null);
  assert.equal(brandingAvailable({ branding_available: 1 }), false);
  assert.equal(brandingAvailable({ branding_available: true }), true);
  assert.equal(renderRequestErrorKey(Object.assign(new Error(), { code: "branding_unavailable" })), "brand.agent");
});
