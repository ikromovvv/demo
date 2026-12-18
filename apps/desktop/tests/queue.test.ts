import assert from "node:assert/strict";
import test from "node:test";
import { canRetryFailed, createQueueActions, type Command, type Snapshot } from "../src/queue.ts";

function state(changes: Partial<Snapshot> = {}): Snapshot {
  return { granted: true, grant: "first", paused: false, pending: 1, failed: 0, progress: { ready: 1, delayed: 0, active: 0, expired: 0, done: 0 }, latest: null, added: null, cancelled: false, ...changes };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}

const displayedGrant = { presented: "first", current: "first", epoch: 1 };

for (const [operation, control] of [
  ["scan", "pause"], ["scan", "revoke"], ["watch_scan", "pause"], ["watch_scan", "revoke"], ["retry_failed", "pause"], ["retry_failed", "revoke"],
] as const) {
  test(`${control} ignores a stale ${operation} result and blocks other scans until it finishes`, async () => {
    const scanning = deferred<Snapshot>();
    const result = state(control === "pause" ? { paused: true } : { granted: false, pending: 0 });
    const calls: Command[] = [];
    const rendered: Snapshot[] = [];
    let scansFinished = 0;
    const app = createQueueActions(async (command) => {
      calls.push(command);
      return command === operation ? scanning.promise : result;
    });
    const handlers = {
      start() {},
      success(snapshot: Snapshot) { rendered.push(snapshot); },
      error() { assert.fail("unexpected error"); },
      finish() {},
      endScan() { scansFinished += 1; },
    };

    const first = app.run(operation, handlers, displayedGrant);
    await app.run("status", handlers);
    await app.run(control, handlers, displayedGrant);
    await app.run("scan", handlers, displayedGrant);
    await app.run("retry_failed", handlers, displayedGrant);
    scanning.resolve(state({ pending: 2, added: 1 }));
    await first;

    assert.deepEqual(calls, [operation, control]);
    assert.deepEqual(rendered, [result]);
    assert.equal(scansFinished, 1);
  });
}

test("a failed scan releases the running state and can be retried", async () => {
  let attempted = 0;
  let errors = 0;
  let success = 0;
  const app = createQueueActions(async () => {
    if (++attempted === 1) throw new Error("unavailable");
    return state();
  });
  const handlers = {
    start() {},
    success() { success += 1; },
    error() { errors += 1; },
    finish() {},
    endScan() {},
  };
  await app.run("scan", handlers, displayedGrant);
  await app.run("scan", handlers, displayedGrant);
  assert.equal(errors, 1);
  assert.equal(success, 1);
});

for (const command of ["scan", "watch_scan", "retry_failed", "pause", "resume", "revoke"] as const) {
  test(`${command} with an absent or replaced grant only refreshes the visible state`, async () => {
    const calls: Command[] = [];
    const current = state({ grant: "replacement" });
    const app = createQueueActions(async (command) => {
      calls.push(command);
      return current;
    });
    const errors: (Snapshot | null | undefined)[] = [];
    const handlers = {
      start() {},
      success() { assert.fail("stale confirmation reported success"); },
      error(refreshed?: Snapshot | null) { errors.push(refreshed); },
      finish() {},
      endScan() {},
    };

    await app.run(command, handlers, { presented: "first", current: "replacement" });
    await app.run(command, handlers, { presented: null, current: "replacement" });
    assert.deepEqual(calls, ["status", "status"]);
    assert.deepEqual(errors, [current, current]);
  });

  test(`${command} binds the displayed grant and refreshes after native rejection`, async () => {
    const replacement = state({ grant: "replacement" });
    const calls: unknown[] = [];
    const app = createQueueActions(async (requested, args) => {
      calls.push([requested, args]);
      if (requested === command) throw new Error("stale grant");
      return replacement;
    });
    let refreshed: Snapshot | null | undefined;
    await app.run(command, {
      start() {},
      success() { assert.fail("native rejection reported success"); },
      error(next) { refreshed = next; },
      finish() {},
      endScan() {},
    }, displayedGrant);
    const expectedArgs = command === "watch_scan" ? { grant: "first", epoch: 1 } : { grant: "first" };
    assert.deepEqual(calls, [[command, expectedArgs], ["status", undefined]]);
    assert.deepEqual(refreshed, replacement);
  });
}

test("retry requires failed jobs and a current unpaused grant", () => {
  for (const snapshot of [
    null,
    state(),
    state({ failed: 2, grant: null }),
    state({ failed: 2, granted: false }),
    state({ failed: 2, paused: true }),
  ]) {
    assert.equal(canRetryFailed(snapshot), false);
  }
  assert.equal(canRetryFailed(state({ failed: 2 })), true);
});

test("retry reports the returned count including zero and leaves future retries available", async () => {
  const counts = [0, 2];
  const outcomes: Snapshot[] = [];
  const app = createQueueActions(async (command, args) => {
    assert.equal(command, "retry_failed");
    assert.deepEqual(args, { grant: "first" });
    const added = counts[outcomes.length];
    return state({ failed: 3 - added, pending: 1 + added, added });
  });
  const handlers = {
    start() {},
    success(snapshot: Snapshot) { outcomes.push(snapshot); },
    error() { assert.fail("unexpected error"); },
    finish() {},
    endScan() {},
  };
  await app.run("retry_failed", handlers, displayedGrant);
  await app.run("retry_failed", handlers, displayedGrant);
  assert.deepEqual(outcomes.map(({ added, failed, pending }) => [added, failed, pending]), [[0, 3, 1], [2, 1, 3]]);
});

test("watch polls only for the displayed unpaused grant and cancels its timer", async (context) => {
  const { scheduleWatch, WATCH_INTERVAL_MS } = await import("../src/queue.ts");
  context.mock.timers.enable({ apis: ["setTimeout"] });
  const scanned: string[] = [];
  const scan = (grant: string) => scanned.push(grant);
  for (const disabled of [
    scheduleWatch(null, state(), false, scan),
    scheduleWatch("first", state({ grant: "second" }), false, scan),
    scheduleWatch("first", state({ paused: true }), false, scan),
    scheduleWatch("first", state(), true, scan),
  ]) assert.equal(disabled, undefined);
  context.mock.timers.tick(WATCH_INTERVAL_MS);
  assert.deepEqual(scanned, []);

  scheduleWatch("first", state(), false, scan)?.();
  context.mock.timers.tick(WATCH_INTERVAL_MS);
  assert.deepEqual(scanned, []);

  scheduleWatch("first", state(), false, scan);
  context.mock.timers.tick(WATCH_INTERVAL_MS * 3);
  assert.deepEqual(scanned, ["first"]);
});
