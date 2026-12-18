import type { Vector3 } from "three";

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

export function replayPlayerSample(sample: number[] | null): sample is number[] {
  return sample !== null && Number.isFinite(sample[0]) && Number.isFinite(sample[1])
    && Number.isFinite(sample[2]) && Number.isFinite(sample[3]);
}

/** Keep the free orbit pose across follow changes, including temporary gaps during seeks. */
export function createReplayCameraView(
  position: Vector3, target: Vector3, center: Vector3, home: Vector3, update: () => void,
) {
  const freePosition = position.clone();
  const freeTarget = target.clone();
  let following = false;
  const atHome = (eye: Vector3, lookAt: Vector3) =>
    eye.distanceToSquared(home) < .0001 && lookAt.distanceToSquared(center) < .0001;

  function fit() {
    following = false;
    position.copy(home);
    target.copy(center);
    update();
  }

  return {
    fit,
    follow(next: boolean) {
      if (next === following) return;
      following = next;
      if (next) {
        freePosition.copy(position);
        freeTarget.copy(target);
      } else {
        position.copy(freePosition);
        target.copy(freeTarget);
        update();
      }
    },
    resize(nextHome: Vector3) {
      const fitOnResize = following ? atHome(freePosition, freeTarget) : atHome(position, target);
      home.copy(nextHome);
      if (!fitOnResize) return;
      if (following) freePosition.copy(home);
      else fit();
    },
  };
}
