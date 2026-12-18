const assert = require("node:assert/strict");
const { test } = require("node:test");
const { consoleCommands, crosshairStorageKey, crosshairStyles, defaultCrosshair, parseCrosshairCommands, readSavedCrosshairs } = require("../lib/crosshair-editor.ts");

test("current CS2 command export round trips editable settings", () => {
  const preset = { ...defaultCrosshair, style: 8, color: "#12a4ff", alpha: 180, gap: 11, tShape: true, recoil: true };
  const commands = consoleCommands(preset);
  assert.match(commands, /cl_crosshair_length 8; cl_crosshair_thickness 2; cl_crosshair_gap 11; cl_crosshaircolor_a 180/);
  assert.doesNotMatch(commands, /cl_crosshairsize|cl_crosshairusealpha|apply_crosshair_code/);
  assert.deepEqual(parseCrosshairCommands(commands, defaultCrosshair), preset);
});

test("import rejects current unsupported values, unknown commands, and share codes", () => {
  assert.equal(parseCrosshairCommands("cl_crosshair_gap -2", defaultCrosshair), null);
  assert.equal(parseCrosshairCommands("cl_crosshairdot 1; exec test.cfg", defaultCrosshair), null);
  assert.equal(parseCrosshairCommands("cl_crosshair_length 99", defaultCrosshair), null);
  assert.equal(parseCrosshairCommands("CSGO-99-99", defaultCrosshair), null);
});

test("crosshair storage is account-specific and discards corrupt presets", () => {
  assert.notEqual(crosshairStorageKey(1), crosshairStorageKey(2));
  assert.deepEqual(readSavedCrosshairs("{"), []);
  assert.deepEqual(readSavedCrosshairs(JSON.stringify([null, { name: "Valid", settings: defaultCrosshair },
    { name: "Bad", settings: { ...defaultCrosshair, color: "invalid" } }])), [{ name: "Valid", settings: defaultCrosshair }]);
});

test("all selectable styles and a colored half outline round trip", () => {
  for (const style of crosshairStyles) {
    const settings = { ...defaultCrosshair, style, outline: 2, outlineColor: "#db5431" };
    const commands = consoleCommands(settings);
    assert.match(commands, /cl_crosshair_drawoutline 2; cl_crosshairoutline_r 219/);
    assert.deepEqual(parseCrosshairCommands(commands, defaultCrosshair), settings);
  }
  assert.equal(parseCrosshairCommands("cl_crosshair_drawoutline 3", defaultCrosshair), null);
});

test("older saved presets retain their enabled or disabled outline", () => {
  for (const outline of [true, false]) {
    const legacy = { ...defaultCrosshair, outline };
    delete legacy.outlineColor;
    const [preset] = readSavedCrosshairs(JSON.stringify([{ name: "Earlier preset", settings: legacy }]));
    assert.equal(preset.settings.outline, Number(outline));
    assert.equal(preset.settings.outlineColor, "#000000");
  }
});
