import type { RoundPositions } from "./api";

export const SURFACE_CELL = 128;
const HEIGHT_BAND = 32;
const MAX_TILES = 2048;

type ReplayTile = { x: number; y: number; z: number };

/** Approximate the observed walkable area with one tile per occupied cell and height band. */
export function buildReplaySurface(positions: RoundPositions["p"]): ReplayTile[] {
  const tiles = new Map<string, ReplayTile>();
  for (const player of Object.keys(positions).sort()) {
    for (const sample of positions[player]) {
      if (!sample) continue;
      const [x, y, , health, z] = sample;
      if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z) || !(health > 0) || !Number.isFinite(health)) continue;
      const column = Math.floor(x / SURFACE_CELL);
      const row = Math.floor(y / SURFACE_CELL);
      const band = Math.floor(z / HEIGHT_BAND);
      const id = `${column},${row},${band}`;
      const tile = tiles.get(id);
      if (tile) {
        tile.z = Math.min(tile.z, z);
      } else if (tiles.size < MAX_TILES) {
        tiles.set(id, { x: (column + 0.5) * SURFACE_CELL, y: (row + 0.5) * SURFACE_CELL, z });
      }
    }
  }
  return [...tiles.values()];
}
