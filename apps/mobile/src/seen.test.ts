import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { compileFunction } from "node:vm";
import ts from "typescript";

const { outputText } = ts.transpileModule(readFileSync(new URL("./seen.ts", import.meta.url), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
});

function seenHarness(holdWrites = false) {
  const pending = Promise.withResolvers<string | null>();
  const writes: string[] = [];
  const completingWrites: ReturnType<typeof Promise.withResolvers<void>>[] = [];
  let reads = 0;
  const exports = {} as typeof import("./seen");
  compileFunction(outputText, ["require", "exports"])((name: string) => {
    if (name === "react") return {
      useEffect: (effect: () => void) => effect(),
      useSyncExternalStore: (_subscribe: unknown, snapshot: () => unknown) => snapshot(),
    };
    if (name === "./store") return {
      load: () => { reads++; return pending.promise; },
      save: async (_key: string, value: string) => {
        writes.push(value);
        if (holdWrites) {
          const completion = Promise.withResolvers<void>();
          completingWrites.push(completion);
          return completion.promise;
        }
      },
    };
    throw new Error(name);
  }, exports);
  return { ...exports, pending, writes, completingWrites, reads: () => reads };
}

const settle = () => new Promise<void>((resolve) => setImmediate(resolve));

test("seen status waits for storage and merges clips watched while loading", async () => {
  const seen = seenHarness();
  assert.equal(seen.useSeenStatus().hydrated, false);
  seen.markSeen(99);
  assert.deepEqual([...seen.useSeen()], [99]);
  assert.deepEqual(seen.writes, []);
  seen.pending.resolve("2,99,12");
  await settle();
  assert.equal(seen.useSeenStatus().hydrated, true);
  assert.deepEqual([...seen.useSeen()], [2, 12, 99]);
  assert.equal(seen.reads(), 1);
  assert.deepEqual(seen.writes, ["2,12,99"]);
});

test("a failed storage read completes setup and keeps current watch history in memory", async () => {
  const seen = seenHarness();
  assert.equal(seen.useSeenStatus().hydrated, false);
  seen.markSeen(7);
  seen.pending.reject(new Error("Secure storage is unavailable"));
  await settle();
  seen.markSeen(8);
  await settle();
  assert.equal(seen.useSeenStatus().hydrated, true);
  assert.deepEqual([...seen.useSeen()], [7, 8]);
  assert.deepEqual(seen.writes, []);
});

test("a clip watched before the hook triggers hydration and persisted history keeps the latest 200 IDs", async () => {
  const seen = seenHarness();
  seen.markSeen(201);
  assert.equal(seen.reads(), 1);
  assert.deepEqual(seen.writes, []);
  seen.pending.resolve(Array.from({ length: 200 }, (_, index) => index + 1).join(","));
  await settle();
  assert.deepEqual(seen.writes[0].split(",").map(Number), Array.from({ length: 200 }, (_, index) => index + 2));
});

test("seen writes are serialized and recover from a failed save", async () => {
  const seen = seenHarness(true);
  seen.useSeenStatus();
  seen.pending.resolve("1");
  await settle();
  seen.markSeen(2);
  await settle();
  seen.markSeen(3);
  await settle();
  assert.deepEqual(seen.writes, ["1,2"]);
  seen.completingWrites[0].reject(new Error("First write failed"));
  await settle();
  assert.deepEqual(seen.writes, ["1,2", "1,2,3"]);
  seen.completingWrites[1].resolve();
});
