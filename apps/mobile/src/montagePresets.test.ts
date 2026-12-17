import assert from "node:assert/strict";
import { test } from "node:test";
import {
  addMontagePreset, MAX_MONTAGE_PRESETS, montagePresetKey, readMontagePresets, removeMontagePreset,
  type MontagePresetSettings,
} from "./match/montagePresets.ts";

const settings: MontagePresetSettings = {
  template: "square", format: "16:9", broadcast_hud: true, beat: true, shake: false, freeze: false,
};

test("preset keys isolate accounts and servers and satisfy SecureStore key rules", () => {
  const key = montagePresetKey("https://demo.example:443/path", 1);
  assert.match(key, /^[a-zA-Z0-9._-]+$/);
  assert.notEqual(key, montagePresetKey("https://demo.example:443/path", 2));
  assert.notEqual(key, montagePresetKey("https://demo.example:443.1", 1));
  assert.notEqual(key, montagePresetKey("https://demo.example:443/path/", 1));
});

test("save and rehydrate only validated style settings and normalize format locks", () => {
  const withPrivateData = { ...settings, token: "token", quote: "quote", rounds: [1], match_id: 7, priority: "fast", victim_pov: true };
  const result = addMontagePreset([], "  Square  ", withPrivateData);
  const expected = [{ name: "Square", settings: { ...settings, format: "1:1" } }];
  assert.deepEqual(result, { presets: expected });
  assert.deepEqual(readMontagePresets(JSON.stringify([
    { name: "Square", account: 42, settings: withPrivateData },
  ])), expected);
});

test("names reject blanks, control characters, long names and case-insensitive Unicode duplicates", () => {
  for (const name of ["  ", "name\nline", "name\u202e", "x".repeat(25)]) {
    assert.deepEqual(addMontagePreset([], name, settings), { error: "invalid" });
  }
  assert.deepEqual(addMontagePreset([{ name: "Café", settings }], "CAFE\u0301", settings), { error: "duplicate" });
  assert.ok("presets" in addMontagePreset([], "x".repeat(24), settings));
});

test("read ignores malformed, unknown, oversized and duplicate entries and keeps five styles", () => {
  for (const raw of [null, "{", "{}","[]".padEnd(2049)]) assert.deepEqual(readMontagePresets(raw), []);
  const valid = Array.from({ length: MAX_MONTAGE_PRESETS + 1 }, (_, i) => ({ name: `Style ${i}`, settings }));
  const parsed = readMontagePresets(JSON.stringify([
    null,
    { name: "Missing effects", settings: { format: "9:16" } },
    { name: "Unsupported format", settings: { ...settings, format: "5:4" } },
    { name: "Wrong type", settings: { ...settings, beat: "true" } },
    valid[0], { ...valid[0], name: "STYLE 0" }, ...valid.slice(1),
  ]));
  assert.deepEqual(parsed.map(({ name }) => name), valid.slice(0, MAX_MONTAGE_PRESETS).map(({ name }) => name));
  assert.deepEqual(addMontagePreset(parsed, "New style", settings), { error: "limit" });
  const remaining = removeMontagePreset(parsed, "Style 0");
  assert.equal(remaining.length, MAX_MONTAGE_PRESETS - 1);
  assert.ok("presets" in addMontagePreset(remaining, "New style", settings));
  assert.equal(parsed.length, MAX_MONTAGE_PRESETS);
});

test("saved palettes round trip and legacy styles restore the default", () => {
  const palette = { ...settings, hud_palette: "sunset" } as const;
  const normalized = { ...palette, format: "1:1" };
  const colored = addMontagePreset([], "Sunset", palette);
  assert.deepEqual(colored, { presets: [{ name: "Sunset", settings: normalized }] });
  assert.deepEqual(readMontagePresets(JSON.stringify([
    { name: "Legacy", settings },
    { name: "Sunset", settings: palette },
    { name: "Unknown palette", settings: { ...settings, hud_palette: "unknown" } },
  ])), [
    { name: "Legacy", settings: { ...settings, format: "1:1" } },
    { name: "Sunset", settings: normalized },
  ]);
  const off = addMontagePreset([], "Game HUD", { ...palette, broadcast_hud: false });
  assert.deepEqual(off, { presets: [{ name: "Game HUD", settings: { ...settings, format: "1:1", broadcast_hud: false } }] });
});

test("save video branding independently of broadcast HUD and read legacy styles", () => {
  const branded: MontagePresetSettings = { ...settings, broadcast_hud: false,
    intro_text: " Cafe\u0301 ", outro_text: " ", logo_text: "a1" };
  const presets = addMontagePreset([], "Video", branded);
  const expected = { ...settings, format: "1:1", broadcast_hud: false, intro_text: "Café", logo_text: "A1" };
  assert.deepEqual(presets, { presets: [{ name: "Video", settings: expected }] });
  assert.deepEqual(readMontagePresets(JSON.stringify([
    { name: "Old", settings }, { name: "Video", settings: branded },
    { name: "Unsafe", settings: { ...branded, outro_text: "\n bad" } },
  ])), [{ name: "Old", settings: { ...settings, format: "1:1" } }, { name: "Video", settings: expected }]);
});

test("five decorated native presets survive capacity limits and incomplete writes", async () => {
  const { loadNativePresets, saveNativePresets } = await import("./match/nativePresetStorage.ts");
  const logo_mark = "67E8F9:" + "+///".repeat(96);
  const entries = Array.from({ length: 5 }, (_, i) => ({
    name: "𐐀".repeat(10) + i,
    settings: { ...settings, format: "1:1" as const, intro_text: "𐐀".repeat(32), outro_text: "𐐁".repeat(32), logo_mark },
  }));
  const data = new Map<string, string>();
  const key = "preset";
  const legacy = [{ name: "Legacy", settings: { ...settings, format: "1:1" as const } }];
  data.set(key, JSON.stringify(legacy));
  let failAt: string | undefined;
  const storage = {
    load: async (id: string) => data.get(id) ?? null,
    save: async (id: string, value: string) => {
      if (id === failAt || Buffer.byteLength(value) > 2048) throw new Error("storage failure");
      data.set(id, value);
    },
    drop: async (id: string) => { data.delete(id); },
  };
  assert.deepEqual(await loadNativePresets(storage, key), legacy);
  await saveNativePresets(storage, key, entries);
  assert.ok(Buffer.byteLength(JSON.stringify(entries)) > 2048);
  assert.deepEqual(await loadNativePresets(storage, key), entries);
  assert.deepEqual(readMontagePresets(JSON.stringify(entries)), entries);
  const replacement = entries.slice(0, 3);
  for (const failure of ["preset.b.1", "preset"]) {
    failAt = failure;
    await assert.rejects(saveNativePresets(storage, key, replacement));
    assert.deepEqual(await loadNativePresets(storage, key), entries);
  }
  failAt = undefined;
  await saveNativePresets(storage, key, replacement);
  assert.deepEqual(await loadNativePresets(storage, key), replacement);
  // Simulate an interrupted write that could not run its cleanup.
  data.set("preset.a.4", JSON.stringify([entries[4]]));
  await saveNativePresets(storage, key, []);
  assert.deepEqual(await loadNativePresets(storage, key), []);
  assert.equal(data.size, 0);
  // A retry can also clean up abandoned storage after the manifest was removed.
  data.set("preset.b.4", JSON.stringify([entries[4]]));
  await saveNativePresets(storage, key, []);
  assert.equal(data.size, 0);
});
