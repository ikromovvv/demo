type Point = [number, number];

export type RadarCalibration = { image: string; pos_x: number; pos_y: number; scale: number; size: number };
export type RadarAsset = { cfg: RadarCalibration; img: HTMLImageElement };

function finitePoint(value: unknown): value is Point {
  return Array.isArray(value) && value.length === 2 && Number.isFinite(value[0]) && Number.isFinite(value[1]);
}

function independentPoints([origin, ...points]: Point[]) {
  const second = points.find(([x, y]) => x !== origin[0] || y !== origin[1]);
  return !!second && points.some(([x, y]) =>
    (x - origin[0]) * (second[1] - origin[1]) !== (y - origin[1]) * (second[0] - origin[0]));
}

export function calibratedRadarPlane(radar: RadarCalibration) {
  const side = radar.scale * radar.size;
  return { side, x: radar.pos_x + side / 2, y: radar.pos_y - side / 2 };
}

export function calibratedRadarProjector(radar: RadarCalibration, viewport: number) {
  const factor = viewport / calibratedRadarPlane(radar).side;
  return (x: number, y: number): Point => [(x - radar.pos_x) * factor, (radar.pos_y - y) * factor];
}

export function readRadarCalibration(value: unknown): RadarCalibration | null {
  if (!value || typeof value !== "object") return null;
  const { image, pos_x, pos_y, scale, size = 1024, control_points } = value as Partial<RadarCalibration> & { control_points?: unknown };
  if (typeof image !== "string" || !/^[a-z0-9_-]+\.(?:png|webp|avif)$/i.test(image)
    || typeof pos_x !== "number" || !Number.isFinite(pos_x) || typeof pos_y !== "number" || !Number.isFinite(pos_y)
    || typeof scale !== "number" || !Number.isFinite(scale) || scale <= 0
    || !Number.isSafeInteger(size) || size <= 0 || !Number.isFinite(scale * size)
    || !Array.isArray(control_points) || control_points.length < 3) return null;

  const cfg = { image, pos_x, pos_y, scale, size };
  const project = calibratedRadarProjector(cfg, size);
  const tolerance = 5 * size / 1024;
  const worldPoints: Point[] = [], pixelPoints: Point[] = [];
  for (const point of control_points as unknown[]) {
    if (!point || typeof point !== "object") return null;
    const { world, pixel } = point as { world?: unknown; pixel?: unknown };
    if (!finitePoint(world) || !finitePoint(pixel)) return null;
    const [x, y] = pixel;
    if (x < 0 || x > size || y < 0 || y > size) return null;
    const [px, py] = project(...world);
    if (!(Math.hypot(px - x, py - y) <= tolerance)) return null;
    worldPoints.push(world);
    pixelPoints.push(pixel);
  }
  return independentPoints(worldPoints) && independentPoints(pixelPoints) ? cfg : null;
}

/** Both viewers accept the same control points and original image dimensions. */
export async function loadRadarAsset(map: string, signal: AbortSignal): Promise<RadarAsset | null> {
  try {
    const response = await fetch("/radars/manifest.json", { signal });
    if (!response.ok) return null;
    const manifest: unknown = await response.json();
    if (signal.aborted || !manifest || typeof manifest !== "object" || !Object.hasOwn(manifest, map)) return null;
    const cfg = readRadarCalibration((manifest as Record<string, unknown>)[map]);
    if (!cfg) return null;
    return await new Promise((resolve) => {
      const img = new Image();
      const finish = (asset: RadarAsset | null) => {
        signal.removeEventListener("abort", cancel);
        img.onload = img.onerror = null;
        resolve(asset);
      };
      const cancel = () => { finish(null); img.removeAttribute("src"); };
      signal.addEventListener("abort", cancel, { once: true });
      img.onload = () => finish(img.naturalWidth === cfg.size && img.naturalHeight === cfg.size ? { cfg, img } : null);
      img.onerror = () => finish(null);
      img.src = `/radars/${cfg.image}`;
    });
  } catch {
    return null;
  }
}
