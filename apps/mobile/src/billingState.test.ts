import assert from "node:assert/strict";
import test from "node:test";
import { Api } from "./api.ts";
import { billingHistory, billingHistoryPage, billingQuotas, createBillingAction, validBilling, billingDate, createBillingSnapshots, newestBilling, operatorQueueTier } from "./account/billingState.ts";

test("older or incomplete billing payloads leave missing limits and history unavailable", () => {
  assert.ok(validBilling({ plan: "free", subscription: null }));
  assert.ok(validBilling({ plan: "free" }));
  assert.equal(validBilling(null), false);
  assert.equal(validBilling({ plan: "free", subscription: true }), false);
  assert.deepEqual(billingHistory(undefined), []);
  assert.deepEqual(billingQuotas(undefined), []);
  assert.deepEqual(billingQuotas({ free: { storage_bytes: 0, api_keys: 2, webhooks: -1 }, pro: { api_keys: 7, ai_budget_x: 3 } }), [
    { key: "storage_bytes", free: 0, pro: null },
    { key: "api_keys", free: 2, pro: 7 },
    { key: "ai_budget_x", free: null, pro: 3 },
  ]);
});

test("all 50 history rows can be reached while each page has at most ten", () => {
  const records = Array.from({ length: 60 }, (_, idx) => ({ id: idx + 1, kind: "promo", days: 10 }));
  const history = billingHistory(records);
  const displayed = Array.from({ length: 5 }, (_, idx) => billingHistoryPage(history, idx + 1).rows);
  assert.ok(displayed.every((rows) => rows.length === 10));
  assert.deepEqual(displayed.flat().map(({ id }) => id), records.slice(0, 50).map(({ id }) => id));
  assert.deepEqual(billingHistoryPage([], 5), { page: 1, pages: 1, rows: [] });
  assert.deepEqual(billingHistoryPage(history.slice(0, 11), 5), { page: 2, pages: 2, rows: history.slice(10, 11) });
});

test("history strips raw metadata, hides refund days, and localizes unknown kinds through a generic key", () => {
  const history = billingHistory([
    { id: 1, kind: "refund", days: 0, amount_minor: 510, currency: "JPY", note: "private", provider_ref: "secret",
      created_at: "2026-12-18T08:00:00Z" },
    { id: 2, kind: "private-provider-kind", days: -3, created_at: "unknown" },
    { id: 2, kind: "promo", days: 3 },
    { id: 3, kind: "admin", days: 0 },
    null,
  ]);
  assert.deepEqual(history, [
    { id: 1, kind: "refund", days: null, date: "2026-12-18T08:00:00Z" },
    { id: 2, kind: "other", days: -3, date: null },
    { id: 3, kind: "admin", days: null, date: null },
  ]);
});

test("pending actions share one write slot and send only the expected request", async (t) => {
  const api = new Api("https://example.test/api/v1", "first");
  const result = Promise.withResolvers<Response>();
  const requests: [string, RequestInit | undefined][] = [];
  t.mock.method(globalThis, "fetch", (url: string, init?: RequestInit) => {
    requests.push([url, init]);
    return result.promise;
  });
  const action = createBillingAction(api, "first");
  const handlers = { start() {}, success() {}, fail: assert.fail };
  const first = action.run({ kind: "promo", code: "FIXTURE" }, handlers);
  await action.run({ kind: "cancel" }, handlers);
  await action.run({ kind: "resume" }, handlers);
  result.resolve(Response.json({ plan: "pro", subscription: null }));
  await first;
  assert.equal(requests.length, 1);
  assert.equal(requests[0][0], api.base + "/billing/promo");
  assert.equal(requests[0][1]?.method, "POST");
  assert.equal(requests[0][1]?.body, '{"code":"FIXTURE"}');
});

test("a stale or unmounted account ignores pending reads and rejects new writes", async (t) => {
  for (const swap of [true, false]) {
    const api = new Api("https://example.test/api/v1", "first");
    const result = Promise.withResolvers<Response>();
    let signal: AbortSignal | null | undefined;
    const request = t.mock.method(globalThis, "fetch", (_url: string, init?: RequestInit) => {
      signal = init?.signal;
      return result.promise;
    });
    const action = createBillingAction(api, "first");
    const outstanding = action.run({ kind: "cancel" }, { start() {}, success: assert.fail, fail: assert.fail });
    if (swap) {
      api.token = "second";
      await action.run({ kind: "resume" }, { start: assert.fail, success: assert.fail, fail: assert.fail });
    } else {
      action.cancel();
      assert.ok(signal?.aborted);
    }
    result.resolve(Response.json({ plan: "pro", operator_queue_tier: "team" }));
    await outstanding;
    assert.equal(request.mock.callCount(), 1);
    request.mock.restore();
  }
});

test("invalid mutation responses clear the write slot and allow retry", async (t) => {
  const api = new Api("https://example.test/api/v1", "first");
  const replies = [new Response(null, { status: 204 }), Response.json({ plan: "free" })];
  t.mock.method(globalThis, "fetch", async () => replies.shift()!);
  const action = createBillingAction(api, "first");
  const completed: string[] = [];
  const handlers = { start() {}, success: () => completed.push("saved"), fail: () => completed.push("failed") };
  await action.run({ kind: "resume" }, handlers);
  await action.run({ kind: "resume" }, handlers);
  assert.deepEqual(completed, ["failed", "saved"]);
});

test("a pull-to-refresh begun before a mutation cannot restore stale state regardless of completion order", async () => {
  for (const readCompletesFirst of [true, false]) {
    const snapshots = createBillingSnapshots();
    await snapshots.read(async () => ({ plan: "free" }));
    const response = Promise.withResolvers<unknown>();
    const reading = snapshots.read(() => response.promise);
    if (readCompletesFirst) response.resolve({ plan: "free" });
    const early = readCompletesFirst ? await reading : null;
    const written = snapshots.recordMutation({ plan: "pro" });
    if (!readCompletesFirst) response.resolve({ plan: "free" });
    assert.equal(newestBilling(early ?? await reading, written).plan, "pro");
    const fresh = await snapshots.read(async () => ({ plan: "free" }));
    assert.equal(newestBilling(fresh, written).plan, "free");
  }
});

test("refresh errors after a mutation preserve the saved snapshot and invalid dates are hidden", async () => {
  const snapshots = createBillingSnapshots();
  const response = Promise.withResolvers<unknown>();
  const reading = snapshots.read(() => response.promise);
  const saved = snapshots.recordMutation({ plan: "pro" });
  response.reject(new Error("Offline"));
  assert.equal(await reading, saved);
  assert.equal(billingDate(null), null);
  assert.equal(billingDate("not-a-date"), null);
  assert.equal(billingDate("2026-12-18T08:00:00Z"), "2026-12-18T08:00:00Z");
});

test("operator queue tier accepts only the three server values", () => {
  for (const tier of ["free", "pro", "team"]) assert.equal(operatorQueueTier(tier), tier);
  for (const value of [undefined, null, "", "future", "TEAM", {}, 1]) assert.equal(operatorQueueTier(value), null);
});

test("operator queue tier follows promo and grant revocation independently of the personal plan", async (t) => {
  const snapshots = createBillingSnapshots();
  const initial = await snapshots.read(async () => ({ plan: "free", operator_queue_tier: "team" }));
  assert.equal(initial.billing.plan, "free");
  assert.equal(operatorQueueTier(initial.billing.operator_queue_tier), "team");

  const pending = Promise.withResolvers<unknown>();
  const stale = snapshots.read(() => pending.promise);
  const api = new Api("https://example.test/api/v1", "first");
  t.mock.method(globalThis, "fetch", async () => Response.json({ plan: "pro", operator_queue_tier: "team" }));
  const action = createBillingAction(api, "first");
  await action.run({ kind: "promo", code: "FIXTURE" }, {
    start() {},
    success: (billing) => snapshots.recordMutation(billing),
    fail: assert.fail,
  });
  pending.resolve({ plan: "free", operator_queue_tier: "free" });
  const promo = await stale;
  assert.equal(promo.billing.plan, "pro");
  assert.equal(operatorQueueTier(promo.billing.operator_queue_tier), "team");

  const revoked = await snapshots.read(async () => ({ plan: "pro", operator_queue_tier: "pro" }));
  assert.equal(newestBilling(revoked, promo).operator_queue_tier, "pro");
  const disabled = await snapshots.read(async () => ({ plan: "pro", operator_queue_tier: null }));
  assert.equal(operatorQueueTier(newestBilling(disabled, promo).operator_queue_tier), null);
  const olderApi = await snapshots.read(async () => ({ plan: "pro" }));
  assert.equal(operatorQueueTier(newestBilling(olderApi, promo).operator_queue_tier), null);
});
