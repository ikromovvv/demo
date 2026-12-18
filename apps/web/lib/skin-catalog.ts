export const catalogURL = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/en/skins.json";

export type Skin = { id: string; weapon: string; name: string; rarity: string; color: string };
export type Loadout = { name: string; items: Record<string, Skin> };

export function skinCatalog(value: unknown): Skin[] {
  if (!Array.isArray(value) || value.length > 5000) return [];
  return value.flatMap((row) => {
    const weapon = row?.weapon?.name;
    const color = row?.rarity?.color;
    if (typeof weapon !== "string" || !weapon || typeof row?.id !== "string" || typeof row?.name !== "string") return [];
    return [{
      id: row.id, weapon, name: row.name,
      rarity: typeof row.rarity?.name === "string" ? row.rarity.name : "",
      color: typeof color === "string" && /^#[\da-f]{6}$/i.test(color) ? color : "#a1a1aa",
    }];
  });
}

export function loadouts(value: unknown): Loadout[] {
  if (!Array.isArray(value)) return [];
  return value.slice(0, 12).flatMap((entry: Loadout) => {
    if (!entry || typeof entry.name !== "string" || !entry.name.trim() || !entry.items || typeof entry.items !== "object") return [];
    const items = Object.values(entry.items).slice(0, 100).filter(skin =>
      skin && typeof skin.id === "string" && typeof skin.name === "string" && typeof skin.weapon === "string"
      && typeof skin.rarity === "string" && /^#[\da-f]{6}$/i.test(skin.color));
    return [{ name: entry.name.slice(0, 40), items: Object.fromEntries(items.map(skin => [skin.weapon, skin])) }];
  });
}
