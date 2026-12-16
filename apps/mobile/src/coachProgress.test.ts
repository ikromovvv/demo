import assert from "node:assert/strict";
import { test } from "node:test";
import type { CareerCoach } from "./api.ts";
import { completedDrills, type SavedDrill } from "./coachProgress.ts";

const plan: CareerCoach = {
  analysed: 5,
  enough_data: true,
  plan: [{ id: "opening_losses", matches: 4, of: 5 }, { id: "team_flash", matches: 3, of: 5 }],
  issues: [],
  strengths: [],
};

test("legacy responses leave progress controls unavailable", () => {
  assert.equal(completedDrills(plan, 0, new Map()), null);
  assert.deepEqual(completedDrills({ ...plan, completed_drills: [] }, 0, new Map()), new Set());
});

test("only current plan drills count once in progress", () => {
  const coach = { ...plan, completed_drills: ["opening_losses", "opening_losses", "old_task"] };
  assert.deepEqual(completedDrills(coach, 0, new Map()), new Set(["opening_losses"]));
});

test("a delayed refresh keeps newer saves and clears until the next snapshot", () => {
  const coach = { ...plan, completed_drills: ["opening_losses"] };
  const saved = new Map<string, SavedDrill>([
    ["opening_losses", { id: "opening_losses", completed: false, revision: 1 }],
    ["team_flash", { id: "team_flash", completed: true, revision: 2 }],
  ]);
  assert.deepEqual(completedDrills(coach, 0, saved), new Set(["team_flash"]));
  assert.deepEqual(completedDrills(coach, 2, saved), new Set(["opening_losses"]));
});
