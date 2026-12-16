import type { CareerCoach, DrillProgress } from "./api";

export function completedPlanDrills(plan: CareerCoach["plan"], completed: unknown): Set<string> | null {
  if (!Array.isArray(completed)) return null;
  const completedIds = new Set(completed);
  return new Set(plan.filter(({ id }) => completedIds.has(id)).map(({ id }) => id));
}

export function confirmDrillProgress(
  previous: Set<string>,
  requested: DrillProgress,
  confirmed: DrillProgress | null,
): Set<string> {
  if (confirmed?.id !== requested.id || confirmed.completed !== requested.completed) {
    throw new Error("Unexpected drill progress response");
  }
  const next = new Set(previous);
  if (confirmed.completed) next.add(confirmed.id);
  else next.delete(confirmed.id);
  return next;
}
