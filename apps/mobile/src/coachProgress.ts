import type { CareerCoach, CoachProgress } from "./api.ts";

export type SavedDrill = CoachProgress & { revision: number };

export function completedDrills(
  coach: CareerCoach,
  snapshotRevision: number,
  saved: ReadonlyMap<string, SavedDrill>,
): Set<string> | null {
  if (!Array.isArray(coach.completed_drills)) return null;
  const fromServer = new Set(coach.completed_drills);
  const completed = new Set<string>();
  for (const { id } of coach.plan) {
    const update = saved.get(id);
    // A refresh that started before a save may still contain the old drill status.
    const checked = update && update.revision > snapshotRevision ? update.completed : fromServer.has(id);
    if (checked) completed.add(id);
  }
  return completed;
}
