import type { ReplayEquipmentChange, RoundPositions } from "./api";

export type RadarView = { zoom: number; x: number; y: number };
export const RADAR_HOME: RadarView = { zoom: 1, x: 0, y: 0 };
export const RADAR_MAX_ZOOM = 3;
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

export type RadarCalibration = { image: string; pos_x: number; pos_y: number; scale: number; size: number };

export function readRadarCalibration(value: unknown): RadarCalibration | null {
  if (!value || typeof value !== "object") return null;
  const { image, pos_x, pos_y, scale, size = 1024 } = value as Partial<RadarCalibration>;
  if (typeof image !== "string" || !/^[a-z0-9_-]+\.(?:png|webp|avif)$/i.test(image)
    || typeof pos_x !== "number" || !Number.isFinite(pos_x) || typeof pos_y !== "number" || !Number.isFinite(pos_y)
    || typeof scale !== "number" || !Number.isFinite(scale) || scale <= 0
    || !Number.isInteger(size) || size <= 0) return null;
  return { image, pos_x, pos_y, scale, size };
}

export function calibratedRadarProjector(radar: RadarCalibration, viewport: number) {
  const factor = viewport / (radar.scale * radar.size);
  return (x: number, y: number): [number, number] => [(x - radar.pos_x) * factor, (radar.pos_y - y) * factor];
}

export function panRadar(view: RadarView, x: number, y: number, size: number): RadarView {
  const edge = size * (1 - view.zoom);
  return { zoom: view.zoom, x: clamp(view.x + x, edge, 0), y: clamp(view.y + y, edge, 0) };
}

export function zoomRadar(view: RadarView, next: number, size: number, anchorX = size / 2, anchorY = size / 2): RadarView {
  const zoom = clamp(next, 1, RADAR_MAX_ZOOM);
  const ratio = zoom / view.zoom;
  return panRadar({
    zoom, x: anchorX - (anchorX - view.x) * ratio, y: anchorY - (anchorY - view.y) * ratio,
  }, 0, 0, size);
}

export function sampleAtTick(ticks: number[], tick: number) {
  let low = 0, high = ticks.length - 1;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (ticks[mid] <= tick) low = mid;
    else high = mid - 1;
  }
  const span = ticks[low + 1] - ticks[low];
  return { index: low, fraction: span > 0 ? clamp((tick - ticks[low]) / span, 0, 1) : 0 };
}

export function radarSample(samples: (number[] | null)[], index: number, fraction: number) {
  const a = samples[index], b = samples[index + 1];
  if (!a) return null;
  if (!b || !fraction || a[3] <= 0 || b[3] <= 0) return a;
  const turn = ((b[2] - a[2]) % 360 + 540) % 360 - 180;
  return [a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction, a[2] + turn * fraction, a[3]];
}

export function equipmentAtSample(changes: readonly ReplayEquipmentChange[] | undefined, index: number) {
  if (!changes?.length || index < changes[0][0]) return null;
  let low = 0, high = changes.length - 1;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (changes[mid][0] <= index) low = mid;
    else high = mid - 1;
  }
  return changes[low][1];
}

export function radarRoundEnd(data: Pick<RoundPositions, "t" | "end_tick">): number {
  const lastSample = data.t.at(-1) ?? 0;
  const end = data.end_tick;
  return typeof end === "number" && Number.isFinite(end) ? Math.max(lastSample, end) : lastSample;
}

type Box = { x: number; y: number; w: number; h: number };
type Label = { x: number; y: number; width: number };
const overlaps = (a: Box, b: Box) =>
  a.x < b.x + b.w + 2 && a.x + a.w + 2 > b.x && a.y < b.y + b.h + 2 && a.y + a.h + 2 > b.y;

export function placeRadarLabels(markers: Label[], size: number, height: number, markerRadius = 10) {
  const occupied: Box[] = markers.map(({ x, y }) =>
    ({ x: x - markerRadius, y: y - markerRadius, w: markerRadius * 2, h: markerRadius * 2 }));
  return markers.map(({ x, y, width }) => {
    for (const offset of [3, height + 5, height * 2 + 7, height * 3 + 9]) {
      const gap = markerRadius + offset;
      const positions = [
        [x - width / 2, y - gap - height], [x + gap, y - height / 2],
        [x - width / 2, y + gap], [x - gap - width, y - height / 2],
        [x + gap, y - gap - height], [x - gap - width, y - gap - height],
        [x + gap, y + gap], [x - gap - width, y + gap],
        [x + gap + width, y - gap - height], [x - gap - 2 * width, y - gap - height],
        [x + gap + width, y + gap], [x - gap - 2 * width, y + gap],
      ];
      for (const [left, top] of positions) {
        const box = { x: clamp(left, 3, size - width - 3), y: clamp(top, 3, size - height - 3), w: width, h: height };
        if (occupied.some((other) => overlaps(box, other))) continue;
        occupied.push(box);
        return box;
      }
    }
    return null;
  });
}

export function radarTimeline(data: RoundPositions) {
  const first = data.t[0], last = radarRoundEnd(data);
  const kinds = { smoke: "rp.k.smoke", fire: "rp.k.fire", flash: "rp.k.flash", he: "rp.k.he",
    plant: "r3.plant", defuse: "r3.defuse", explode: "r3.explode" } as const;
  return [
    ...data.kills.map((kill) => ({ ...kill, kind: "kill" as const, label: "r3.kill" as const })),
    ...(data.events ?? []).map((event) => ({ ...event, label: kinds[event.kind] })),
  ].filter((event) => event.tick >= first && event.tick <= last).sort((a, b) => a.tick - b.tick);
}
