import assert from "node:assert/strict";
import test from "node:test";
import { createAlertReadAction, notificationMatch, type AlertRead } from "./alertActions.ts";
import { Api } from "./api.ts";
import { refreshNotifications, subscribeLive } from "./live.ts";

test("only direct positive safe match IDs can open an alert destination", () => {
  assert.equal(notificationMatch("/matches/42"), 42);
  for (const url of [null, "/support", "/matches/0", "/matches/42\n", "/matches/42?x=1",
    "/matches/42/", "//matches/42", "https://example.test/matches/42", "/matches/9007199254740992"]) {
    assert.equal(notificationMatch(url), null, url ?? "null");
  }
});

test("notification reading sends the existing single and all payloads through the API", async (t) => {
  const api = new Api("https://example.test/api/v1", "test");
  const signal = new AbortController().signal;
  const calls: { url: string; init?: RequestInit }[] = [];
  t.mock.method(globalThis, "fetch", async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    return Response.json({ unread: 2 });
  });

  assert.deepEqual(await api.readNotifications({ read: [42] }, signal), { unread: 2 });
  await api.readNotifications({ all: true }, signal);
  assert.deepEqual(calls.map(({ url, init }) => ({
    url, method: init?.method, body: init?.body, signal: init?.signal,
  })), [
    { url: api.base + "/auth/notifications", method: "POST", body: '{"read":[42]}', signal },
    { url: api.base + "/auth/notifications", method: "POST", body: '{"all":true}', signal },
  ]);
});

test("one read runs at a time and failed reads can be retried", async () => {
  const first = Promise.withResolvers<{ unread: number }>();
  const requests: AlertRead[] = [];
  const events: string[] = [];
  const action = createAlertReadAction((selection) => {
    requests.push(selection);
    return requests.length === 1 ? first.promise : Promise.resolve({ unread: 3 });
  }, (signal) => !signal.aborted);
  const handlers = {
    start: () => events.push("begin"),
    fail: () => events.push("error"),
    success: (count: number) => events.push(`success ${count}`),
  };

  const request = action.run({ read: [42] }, handlers);
  await action.run({ read: [42] }, handlers);
  await action.run({ all: true }, handlers);
  first.reject(new Error("offline"));
  await request;
  await action.run({ read: [42] }, handlers);
  assert.deepEqual(requests, [{ read: [42] }, { read: [42] }]);
  assert.deepEqual(events, ["begin", "error", "begin", "success 3"]);
});

test("an unmounted or changed account never receives a late read result", async () => {
  for (const endSession of ["unmount", "token change"]) {
    const pending = Promise.withResolvers<{ unread: number }>();
    let current = true;
    let startedSignal: AbortSignal | undefined;
    const action = createAlertReadAction((_, signal) => {
      startedSignal = signal;
      return pending.promise;
    }, (signal) => current && !signal.aborted);
    const request = action.run({ all: true }, { start() {}, fail: assert.fail, success: () => assert.fail() });
    if (endSession === "unmount") {
      action.cancel();
      assert.equal(startedSignal?.aborted, true);
    } else current = false;
    pending.resolve({ unread: 0 });
    await request;
  }
});

test("local read refresh reaches the list and badge for the current session only", () => {
  const api = new Api("https://example.test/api/v1", "current");
  const other = new Api("https://example.test/api/v1", "other");
  const calls: string[] = [];
  const unsubList = subscribeLive(api, "notifications", () => calls.push("list"));
  const unsubBadge = subscribeLive(api, "notifications", () => calls.push("badge"));
  const unsubOther = subscribeLive(other, "notifications", () => calls.push("other"));
  const unsubDemos = subscribeLive(api, "demos", () => calls.push("demos"));
  refreshNotifications(api, "old");
  refreshNotifications(api, "current");
  unsubList();
  refreshNotifications(api, "current");
  unsubBadge();
  unsubOther();
  unsubDemos();
  assert.deepEqual(calls, ["list", "badge", "badge"]);
});

test("invalid JSON and malformed success replies clear pending state and allow retry", async (t) => {
  const api = new Api("https://example.test/api/v1", "test");
  const responses = [
    new Response("invalid JSON"),
    new Response(null, { status: 204 }),
    ...[{}, { unread: -1 }, { unread: 1.5 }, { unread: "2" }, { unread: Number.MAX_SAFE_INTEGER + 1 }]
      .map((value) => Response.json(value)),
    Response.json({ unread: 0 }),
  ];
  t.mock.method(globalThis, "fetch", () => Promise.resolve(responses.shift()!));
  const action = createAlertReadAction(api.readNotifications, (signal) => api.isCurrentToken("test", signal));
  const events: string[] = [];
  const handlers = {
    start: () => events.push("start"),
    fail: () => events.push("error"),
    success: (unread: number) => events.push(`success ${unread}`),
  };
  while (responses.length) await action.run({ read: [42] }, handlers);
  assert.deepEqual(events, [...Array.from({ length: 7 }, () => ["start", "error"]).flat(), "start", "success 0"]);
});

test("a stalled request is aborted, retry succeeds and a late response is ignored", async () => {
  const first = Promise.withResolvers<{ unread: number }>();
  const signals: AbortSignal[] = [];
  const events: string[] = [];
  const action = createAlertReadAction((_, signal) => {
    signals.push(signal);
    return signals.length === 1 ? first.promise : Promise.resolve({ unread: 2 });
  }, (signal) => !signal.aborted, 5);
  const handlers = {
    start: () => events.push("start"),
    fail: () => events.push("error"),
    success: (unread: number) => events.push(`success ${unread}`),
  };

  await action.run({ all: true }, handlers);
  assert.equal(signals[0]?.aborted, true);
  await action.run({ all: true }, handlers);
  first.resolve({ unread: 99 });
  await new Promise<void>((resolve) => setImmediate(resolve));
  assert.deepEqual(events, ["start", "error", "start", "success 2"]);
});
