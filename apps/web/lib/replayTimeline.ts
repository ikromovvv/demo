import type { ReplayEvent, RoundPositions } from "./api";

type Kill = RoundPositions["kills"][number];
type Marker = { tick: number; kind: "kill"; kill: Kill }
  | { tick: number; kind: ReplayEvent["kind"]; event: ReplayEvent };

type BombPhase = { plant: ReplayEvent; until: number };
type ReplayFrame = { index: number; fraction: number; tick: number };

export function clampSeek(relativeTick: number, duration: number): number {
  if (!Number.isFinite(duration) || Number.isNaN(relativeTick)) return 0;
  return Math.max(0, Math.min(duration, relativeTick));
}

export function buildReplayTimeline(data: Pick<RoundPositions, "t" | "start_tick" | "kills" | "events">) {
  const markers: Marker[] = [
    ...(data.kills ?? []).map((kill): Marker => ({ tick: kill.tick, kind: "kill", kill })),
    ...(data.events ?? []).map((event): Marker => ({ tick: event.tick, kind: event.kind, event })),
  ].filter((marker) => Number.isFinite(marker.tick)).sort((a, b) => a.tick - b.tick);

  const sampleStart = data.t[0] ?? data.start_tick;
  const start = Math.min(sampleStart, markers[0]?.tick ?? sampleStart);
  const sampleEnd = data.t.at(-1) ?? sampleStart;
  const end = Math.max(sampleEnd, markers.at(-1)?.tick ?? sampleEnd);

  const bombPhases: BombPhase[] = [];
  let active: BombPhase | undefined;
  for (const marker of markers) {
    if (marker.kind === "plant") {
      if (active) active.until = marker.tick;
      active = { plant: marker.event, until: Infinity };
      bombPhases.push(active);
    } else if ((marker.kind === "defuse" || marker.kind === "explode") && active) {
      active.until = marker.tick;
      active = undefined;
    }
  }
  return { start, end, duration: Math.max(0, end - start), markers, bombPhases };
}

export function bombAt(phases: readonly BombPhase[], absoluteTick: number): ReplayEvent | null {
  return phases.find(({ plant, until }) => plant.tick <= absoluteTick && absoluteTick < until)?.plant ?? null;
}

export function replayFrame(ticks: readonly number[], relativeTick: number): ReplayFrame | null {
  if (!ticks.length) return null;
  const start = ticks[0];
  const tick = start + clampSeek(relativeTick, ticks[ticks.length - 1] - start);
  // Find the last sample at or before the current tick, including duplicate timestamps.
  let low = 0;
  let high = ticks.length;
  while (low + 1 < high) {
    const middle = Math.floor((low + high) / 2);
    if (ticks[middle] <= tick) low = middle;
    else high = middle;
  }
  const fraction = high < ticks.length ? (tick - ticks[low]) / (ticks[high] - ticks[low]) : 0;
  return { index: low, fraction, tick };
}

export function sampleAt(samples: readonly (number[] | null)[], frame: ReplayFrame | null): number[] | null {
  if (!frame) return null;
  const { index, fraction } = frame;
  const previous = samples[index];
  if (!previous || fraction === 0) return previous ?? null;
  const next = samples[index + 1];
  if (!next) return null;

  const interpolate = (field: number) => previous[field] + (next[field] - previous[field]) * fraction;
  const position = [interpolate(0), interpolate(1), previous[2], previous[3]];
  if (Number.isFinite(previous[4]) && Number.isFinite(next[4])) {
    position.push(interpolate(4));
    if (Number.isFinite(previous[5]) && Number.isFinite(next[5])) position.push(interpolate(5));
  }
  return position;
}
