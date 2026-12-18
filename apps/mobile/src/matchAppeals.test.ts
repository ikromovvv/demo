import assert from "node:assert/strict";
import test from "node:test";
import { Api, ApiError, type MatchAppeal, type MatchIntegrity } from "./api.ts";
import { appealMessage, createMatchAppeals, type AppealState } from "./matchAppeals.ts";

const explanation = "Please review this match.";
const open: MatchAppeal = {
  id: 17, status: "open", message: explanation, decision_note: "", created_at: "2026-12-18T10:00:00Z", decided_at: null,
};
const allowed: MatchIntegrity = { status: "held", can_appeal: true, appeals: [] };
const submitted: MatchIntegrity = { status: "held", can_appeal: false, appeals: [open] };

function setup(timeout = 1000) {
  let read = async (): Promise<MatchIntegrity> => allowed;
  let post = async (): Promise<MatchAppeal> => open;
  let latest: AppealState | undefined;
  const calls: { method: string; matchId: number; message?: string; signal: AbortSignal }[] = [];
  const api = {
    token: "owner",
    isCurrentToken(token: string | null) { return this.token === token; },
    matchIntegrity(matchId: number, signal: AbortSignal) {
      calls.push({ method: "GET", matchId, signal });
      return read();
    },
    openMatchAppeal(matchId: number, message: string, signal: AbortSignal) {
      calls.push({ method: "POST", matchId, message, signal });
      return post();
    },
  };
  const actions = createMatchAppeals(api, 9, (state) => { latest = state; }, timeout);
  return {
    api, actions, calls, latest: () => latest,
    useRead: (fn: typeof read) => { read = fn; },
    usePost: (fn: typeof post) => { post = fn; },
  };
}

test("validates the trimmed reason in Unicode code points", () => {
  assert.equal(appealMessage(" " + "🎯".repeat(9)), null);
  assert.equal(appealMessage(" " + "🎯".repeat(10)), "🎯".repeat(10));
  assert.equal(appealMessage("🎯".repeat(1000))?.length, 2000);
  assert.equal(appealMessage("🎯".repeat(1001)), null);
});

test("only an explicit valid submission sends one POST despite a double tap", async () => {
  const { actions, calls, latest } = setup();
  await actions.refresh();
  await actions.submit("short");
  assert.deepEqual(calls.map((call) => call.method), ["GET"]);
  await Promise.all([actions.submit(" " + explanation), actions.submit(explanation)]);
  assert.deepEqual(calls.map((call) => [call.matchId, call.method]), [[9, "GET"], [9, "POST"]]);
  assert.equal(calls[1].message, explanation);
  assert.deepEqual(latest()?.result, submitted);
});

test("permission failure removes all private history and prevents submission", async () => {
  const { actions, calls, latest, useRead } = setup();
  await actions.refresh();
  useRead(async () => { throw new ApiError("Forbidden", 403); });
  await actions.refresh();
  await actions.submit(explanation);
  assert.equal(latest()?.result, null);
  assert.equal(latest()?.error, null);
  assert.deepEqual(calls.map((call) => call.method), ["GET", "GET"]);
});

for (const code of ["already_open", "limit", "nothing_to_appeal"]) {
  test(`${code} conflict refreshes history and blocks a second POST`, async () => {
    const { actions, calls, latest, useRead, usePost } = setup();
    await actions.refresh();
    usePost(async () => { throw new ApiError("Conflict", 400, code); });
    useRead(async () => ({ ...submitted, status: code === "nothing_to_appeal" ? "ok" : "held" }));
    await actions.submit(explanation);
    await actions.submit(explanation);
    assert.equal(latest()?.result?.can_appeal, false);
    assert.deepEqual(calls.map((call) => call.method), ["GET", "POST", "GET"]);
  });
}

test("POST timeout resolves against the submitted appeal without repeating the write", async () => {
  const { actions, calls, latest, useRead, usePost } = setup(15);
  await actions.refresh();
  usePost(() => new Promise(() => {}));
  useRead(async () => submitted);
  await actions.submit(explanation);
  assert.equal(calls[1].signal.aborted, true);
  assert.deepEqual(calls.map((call) => call.method), ["GET", "POST", "GET"]);
  assert.equal(latest()?.error, null);
  assert.deepEqual(latest()?.result, submitted);
});

test("after a failed reconciliation a read is required before retrying", async () => {
  const { actions, calls, latest, useRead, usePost } = setup();
  await actions.refresh();
  usePost(async () => { throw new Error("Connection lost"); });
  useRead(async () => { throw new Error("Offline"); });
  await actions.submit(explanation);
  assert.equal(latest()?.error, "unknown");
  await actions.submit(explanation);
  assert.equal(calls.length, 3);
  useRead(async () => allowed);
  await actions.refresh();
  assert.equal(latest()?.error, "send");
  usePost(async () => open);
  await actions.submit(explanation);
  assert.equal(latest()?.error, null);
  assert.equal(latest()?.result?.appeals[0].id, open.id);
});

for (const changed of ["account", "match"]) {
  test(`a late POST cannot reconcile or publish after changing ${changed}`, async () => {
    const { actions, api, calls, latest, usePost } = setup();
    await actions.refresh();
    let resolve: (item: MatchAppeal) => void = () => {};
    usePost(() => new Promise((done) => { resolve = done; }));
    const submission = actions.submit(explanation);
    if (changed === "account") api.token = "different";
    else actions.close();
    resolve(open);
    await submission;
    assert.equal(latest()?.result?.appeals.length, 0);
    assert.equal(calls.length, 2);
  });
}

for (const badPost of ['{"id":', '{"id":17,"status":"open"}']) {
  test(`malformed 201 response reconciles using one GET and never reposts (${badPost})`, async (t) => {
    const api = new Api("https://demo.example", "owner");
    const calls: string[] = [];
    const responses = [
      Response.json(allowed),
      new Response(badPost, { status: 201 }),
      Response.json(submitted),
    ];
    t.mock.method(globalThis, "fetch", async (_url: string, init?: RequestInit) => {
      calls.push(init?.method ?? "");
      return responses.shift()!;
    });
    let latest: AppealState | undefined;
    const actions = createMatchAppeals(api, 9, (state) => { latest = state; });
    t.after(actions.close);
    await actions.refresh();
    await actions.submit(explanation);
    assert.deepEqual(calls, ["GET", "POST", "GET"]);
    assert.deepEqual(latest?.result, submitted);
    assert.equal(latest?.error, null);
  });
}

test("invalid GET responses fail safely during both load and reconciliation", async (t) => {
  const api = new Api("https://demo.example", "owner");
  const calls: string[] = [];
  const responses = [
    new Response('{"appeals":['),
    Response.json(allowed),
    new Response('{"id":', { status: 201 }),
    Response.json({ ...submitted, appeals: [null] }),
    Response.json(submitted),
  ];
  t.mock.method(globalThis, "fetch", async (_url: string, init?: RequestInit) => {
    calls.push(init?.method ?? "");
    return responses.shift()!;
  });
  let latest: AppealState | undefined;
  const actions = createMatchAppeals(api, 9, (state) => { latest = state; });
  t.after(actions.close);
  await actions.refresh();
  assert.equal(latest?.result, null);
  assert.equal(latest?.error, "load");
  await actions.refresh();
  await actions.submit(explanation);
  assert.deepEqual(latest?.result, allowed);
  assert.equal(latest?.error, "unknown");
  await actions.submit(explanation);
  assert.deepEqual(calls, ["GET", "GET", "POST", "GET"]);
  await actions.refresh();
  assert.deepEqual(latest?.result, submitted);
  assert.equal(latest?.error, null);
});
