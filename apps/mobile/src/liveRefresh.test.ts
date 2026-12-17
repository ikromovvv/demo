import assert from "node:assert/strict";
import { test } from "node:test";
import { createLiveRefresh } from "./liveRefresh.ts";

const tick = () => new Promise<void>((done) => setImmediate(done));

test("bursts share a read and keep one follow-up including a manual reload", async () => {
  const reads: ((error?: Error) => void)[] = [];
  const errors: unknown[] = [];
  const refresh = createLiveRefresh(async () => {
    await new Promise<void>((done, fail) => reads.push((error) => error ? fail(error) : done()));
  }, () => true, { accept: () => {}, reject: (error) => errors.push(error) });

  refresh.refresh();
  refresh.refresh();
  await tick();
  assert.equal(reads.length, 1);

  refresh.refresh();
  refresh.refresh(true);
  refresh.refresh();
  reads[0]();
  await tick();
  assert.equal(reads.length, 2);
  const error = new Error("manual reload failed");
  reads[1](error);
  await tick();
  assert.deepEqual(errors, [error]);
  assert.equal(reads.length, 2);
  refresh.close();
});

test("a hung read times out, a manual reload can run, and a late result is ignored", async (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  let finishFirst: ((data: string) => void) | undefined;
  const signals: AbortSignal[] = [];
  const accepted: string[] = [];
  const refresh = createLiveRefresh(async (signal) => {
    signals.push(signal);
    if (signals.length > 1) return "fresh";
    return new Promise<string>((done) => { finishFirst = done; });
  }, () => true, { accept: (data) => accepted.push(data), timeoutMs: 100 });

  refresh.refresh();
  await tick();
  refresh.refresh(true);
  context.mock.timers.tick(100);
  await tick();
  assert.equal(signals[0].aborted, true);
  assert.equal(signals[1].aborted, false);
  assert.deepEqual(accepted, ["fresh"]);
  finishFirst?.("stale");
  await tick();
  assert.deepEqual(accepted, ["fresh"]);
  refresh.close();
});

test("navigation aborts an in-flight read and clears its follow-up", async () => {
  let reads = 0;
  let signal: AbortSignal | undefined;
  let finish: (() => void) | undefined;
  const refresh = createLiveRefresh(async (currentSignal) => {
    reads++;
    signal = currentSignal;
    await new Promise<void>((done) => { finish = done; });
  }, () => true, { accept: () => assert.fail("disposed read was accepted") });
  refresh.refresh();
  await tick();
  refresh.refresh();
  refresh.close();
  assert.equal(signal?.aborted, true);
  finish?.();
  await tick();
  assert.equal(reads, 1);
});

test("a token replacement before a queued read stops the read", async () => {
  let current = true;
  let reads = 0;
  const refresh = createLiveRefresh(async () => { reads++; }, () => current, { accept: () => {} });
  refresh.refresh();
  current = false;
  await tick();
  assert.equal(reads, 0);
  refresh.close();
});
