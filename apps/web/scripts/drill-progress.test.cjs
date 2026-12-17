const assert = require("node:assert/strict");
const { test } = require("node:test");
const { completedPlanDrills, confirmDrillProgress } = require("../lib/drillProgress.ts");

test("legacy plans hide progress controls while empty progress enables them", () => {
  const plan = [{ id: "a" }, { id: "b" }];
  assert.equal(completedPlanDrills(plan, undefined), null);
  assert.deepEqual(completedPlanDrills(plan, []), new Set());
  assert.deepEqual(completedPlanDrills(plan, ["a", "a", "old", 1]), new Set(["a"]));
});

test("only a matching server confirmation applies changes to the checklist", () => {
  const current = new Set(["a"]);
  const request = { id: "b", completed: true };
  assert.deepEqual(confirmDrillProgress(current, request, request), new Set(["a", "b"]));
  assert.deepEqual(confirmDrillProgress(current, { id: "a", completed: false }, { id: "a", completed: false }), new Set());
  assert.throws(() => confirmDrillProgress(current, request, { id: "a", completed: true }));
  assert.throws(() => confirmDrillProgress(current, request, { id: "b", completed: false }));
  assert.throws(() => confirmDrillProgress(current, request, null));
  assert.deepEqual(current, new Set(["a"]));
});

test("practice endpoints send only the intended update and support cancellation", async (t) => {
  const { API_URL, getCareerCoach, saveDrillProgress } = require("../lib/api.ts");
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ id: "a", completed: false }));
  const { signal } = new AbortController();
  await getCareerCoach(signal);
  await saveDrillProgress({ id: "a", completed: false }, signal);
  const [get, post] = fetch.mock.calls.map(({ arguments: args }) => args);
  assert.equal(get[0], `${API_URL}/coach`);
  assert.equal(get[1].signal, signal);
  assert.equal(get[1].cache, "no-store");
  assert.equal(post[0], `${API_URL}/coach/progress`);
  assert.equal(post[1].method, "POST");
  assert.equal(post[1].signal, signal);
  assert.deepEqual(JSON.parse(post[1].body), { id: "a", completed: false });
});
