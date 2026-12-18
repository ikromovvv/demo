import assert from "node:assert/strict";
import test from "node:test";
import { createQueueActions, type Command, type Snapshot } from "../src/queue.ts";

function state(changes: Partial<Snapshot> = {}): Snapshot {
  return { granted: true, grant: "first", paused: false, pending: 1, failed: 0, latest: null, added: null, cancelled: false, ...changes };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}

const displayedGrant = { presented: "first", current: "first" };

for (const control of ["pause", "revoke"] as const) {
  test(`${control} ignores a stale scan result and prevents a second scan while the first runs`, async () => {
    const scanning = deferred<Snapshot>();
    const result = state(control === "pause" ? { paused: true } : { granted: false, pending: 0 });
    const calls: Command[] = [];
    const rendered: Snapshot[] = [];
    let scansFinished = 0;
    const app = createQueueActions(async (command) => {
      calls.push(command);
      return command === "scan" ? scanning.promise : result;
    });
    const handlers = {
      start() {},
      success(snapshot: Snapshot) { rendered.push(snapshot); },
      error() { assert.fail("unexpected error"); },
      finish() {},
      endScan() { scansFinished += 1; },
    };

    const first = app.run("scan", handlers, displayedGrant);
    await app.run("status", handlers);
    await app.run(control, handlers, displayedGrant);
    await app.run("scan", handlers, displayedGrant);
    scanning.resolve(state({ pending: 2, added: 1 }));
    await first;

    assert.deepEqual(calls, ["scan", control]);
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

for (const command of ["scan", "pause", "resume", "revoke"] as const) {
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
    }, { presented: "first", current: "first" });
    assert.deepEqual(calls, [[command, { grant: "first" }], ["status", undefined]]);
    assert.deepEqual(refreshed, replacement);
  });
}
