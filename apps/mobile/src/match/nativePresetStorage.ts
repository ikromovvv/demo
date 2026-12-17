import { MAX_MONTAGE_PRESETS, readMontagePresets, type MontagePreset } from "./montagePresets.ts";

type PresetStorage = {
  load(key: string): Promise<string | null>;
  save(key: string, value: string): Promise<void>;
  drop(key: string): Promise<void>;
};

function manifest(raw: string | null) {
  const match = raw?.match(/^parts-v1:([ab]):([1-5])$/);
  return match ? { bank: match[1], count: Number(match[2]) } : null;
}

function entryKey(key: string, bank: string, index: number) {
  return `${key}.${bank}.${index}`;
}

export async function loadNativePresets(storage: PresetStorage, key: string) {
  const raw = await storage.load(key);
  const parts = manifest(raw);
  if (!parts) return readMontagePresets(raw);
  const entries = [];
  for (let i = 0; i < parts.count; i++) {
    const entry = await storage.load(entryKey(key, parts.bank, i));
    if (!entry || readMontagePresets(entry).length !== 1) throw new Error("Saved montage style could not be read");
    entries.push(entry.slice(1, -1));
  }
  const presets = readMontagePresets("[" + entries.join(",") + "]");
  if (presets.length !== parts.count) throw new Error("Saved montage styles could not be read");
  return presets;
}

export async function saveNativePresets(storage: PresetStorage, key: string, presets: MontagePreset[]) {
  if (presets.length > MAX_MONTAGE_PRESETS) throw new Error("Too many saved montage styles");
  const previous = manifest(await storage.load(key));
  if (!presets.length) {
    await storage.drop(key);
    for (const bank of ["a", "b"]) {
      for (let i = 0; i < MAX_MONTAGE_PRESETS; i++) await storage.drop(entryKey(key, bank, i));
    }
    return;
  } else {
    // Keep the active bank readable until the complete replacement is committed.
    const bank = previous?.bank === "a" ? "b" : "a";
    try {
      for (const [i, preset] of presets.entries()) {
        await storage.save(entryKey(key, bank, i), JSON.stringify([preset]));
      }
      await storage.save(key, `parts-v1:${bank}:${presets.length}`);
    } catch (error) {
      for (const i of presets.keys()) await storage.drop(entryKey(key, bank, i)).catch(() => {});
      throw error;
    }
  }
  if (previous) {
    for (let i = 0; i < previous.count; i++) {
      await storage.drop(entryKey(key, previous.bank, i)).catch(() => {});
    }
  }
}
