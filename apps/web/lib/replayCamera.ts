export const REPLAY_FOV = 55;
const defaultBounds = [-400, -400, 400, 400] as const;
type Bounds = readonly [number, number, number, number];

export function replayExtents(positions: Record<string, (number[] | null)[]>, mapBounds: Bounds | null) {
  let minX = Infinity, minY = Infinity, minZ = Infinity;
  let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  for (const samples of Object.values(positions)) {
    for (const sample of samples) {
      if (!sample || !Number.isFinite(sample[0]) || !Number.isFinite(sample[1])) continue;
      const [x, y, , , z] = sample;
      minX = Math.min(minX, x);
      maxX = Math.max(maxX, x);
      minY = Math.min(minY, y);
      maxY = Math.max(maxY, y);
      if (Number.isFinite(z)) {
        minZ = Math.min(minZ, z);
        maxZ = Math.max(maxZ, z);
      }
    }
  }
  const hasSamples = Number.isFinite(minX);
  const hasHeight = Number.isFinite(minZ);
  if (!hasSamples) [minX, minY, maxX, maxY] = mapBounds ?? defaultBounds;
  if (!hasHeight) minZ = maxZ = 0;
  // Include space for player models, labels and effect markers around the observed positions.
  const radius = Math.max(400, Math.hypot(maxX - minX, maxY - minY, maxZ - minZ) / 2 + 144);
  return {
    x: (minX + maxX) / 2, y: (minY + maxY) / 2, z: (minZ + maxZ) / 2,
    floor: minZ - 8, radius, hasSamples, hasHeight,
    span: Math.max(maxX - minX, maxY - minY, 800),
  };
}

// The bounding sphere must fit in both axes. The narrower axis dominates in portrait.
export function replayCameraDistance(radius: number, aspect: number) {
  const vertical = REPLAY_FOV * Math.PI / 360;
  const horizontal = Math.atan(Math.tan(vertical) * Math.max(.01, aspect));
  return radius / Math.sin(Math.min(vertical, horizontal));
}
