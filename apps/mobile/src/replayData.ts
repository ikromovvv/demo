import { serverAddress } from "./logic.ts";

export type Bounds = [number, number, number, number];
export type Projection = (x: number, y: number) => [number, number];
export type Radar = { uri: string; x: number; y: number; worldSize: number };
export type Heatmap = { map: string; bounds: Bounds; samples: number; grid: number[][] };
export type HeatSide = "all" | "T" | "CT";

export function radarDirectory(config: string, development?: boolean): string | null {
  if (!/^https?:\/\//i.test(config.trim())) return null;
  const parsed = serverAddress(config, development);
  if (!("base" in parsed)) return null;
  return config.trim().replace(/\/+$/, "");
}

export function radarFor(manifest: unknown, map: string, directory: string): Radar | null {
  if (!manifest || typeof manifest !== "object" || !Object.hasOwn(manifest, map)) return null;
  const entry = (manifest as Record<string, unknown>)[map];
  if (!entry || typeof entry !== "object") return null;
  const { image, pos_x, pos_y, scale, size = 1024 } = entry as Record<string, unknown>;
  if (typeof image !== "string" || !/^[a-z0-9_-]+\.(png|webp|jpe?g)$/i.test(image)
      || typeof pos_x !== "number" || !Number.isFinite(pos_x)
      || typeof pos_y !== "number" || !Number.isFinite(pos_y)
      || typeof scale !== "number" || !Number.isFinite(scale) || scale <= 0
      || typeof size !== "number" || !Number.isInteger(size) || size <= 0
      || !Number.isFinite(scale * size)) return null;
  return { uri: `${directory}/${image}`, x: pos_x, y: pos_y, worldSize: scale * size };
}

export function radarProjection(radar: Radar, size: number): Projection {
  const factor = size / radar.worldSize;
  return (x, y) => [(x - radar.x) * factor, (radar.y - y) * factor];
}

export function heatmapPath(matchId: number, side: HeatSide, steamid?: string): string {
  return `/matches/${matchId}/heatmap?side=${side}${steamid ? `&steamid=${encodeURIComponent(steamid)}` : ""}`;
}

export function heatmapCells({ grid, bounds }: Heatmap, project: Projection) {
  const [x0, y0, x1, y1] = bounds;
  const rows = grid.length, cols = grid[0]?.length ?? 0;
  const width = Math.max(1, x1 - x0) / cols, height = Math.max(1, y1 - y0) / rows;
  const max = grid.reduce((peak, row) => row.reduce((current, n) => Math.max(current, n), peak), 1);
  return grid.flatMap((row, gy) => row.flatMap((n, gx) => {
    if (n <= 0) return [];
    const [left, bottom] = project(x0 + gx * width, y0 + gy * height);
    const [right, top] = project(x0 + (gx + 1) * width, y0 + (gy + 1) * height);
    return [{ key: `${gx}:${gy}`, x: left, y: top, width: right - left, height: bottom - top, opacity: 0.16 + 0.74 * Math.sqrt(n / max) }];
  }));
}
