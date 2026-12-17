import assert from "node:assert/strict";
import { test } from "node:test";
import { createSessionStore } from "./sessionStore.ts";

const base = "https://demo.example/api/v1";
const other = "https://other.example/api/v1";
const sessionKey = "session.v1";

function memory(entries: [string, string][] = []) {
  const data = new Map(entries);
  return {
    data,
    load: async (key: string) => data.get(key) ?? null,
    save: async (key: string, value: string) => { data.set(key, value); },
    drop: async (key: string) => { data.delete(key); },
  };
}

test("persists the API base and token together in one versioned record", async () => {
  const storage = memory();
  await createSessionStore(storage).write(base, "sample-token");
  assert.deepEqual([...storage.data.keys()], [sessionKey]);
  assert.deepEqual(await createSessionStore(storage).restore(), { base, token: "sample-token" });
});

test("discards the split legacy credential and preserves the server preference", async () => {
  const storage = memory([["server", other], ["token", "old-token"]]);
  assert.equal(await createSessionStore(storage).restore(), null);
  assert.equal(storage.data.has("token"), false);
  assert.equal(storage.data.get("server"), other);
});

test("rejects malformed, noncanonical and plaintext release session records", async () => {
  for (const raw of [
    "", "[", "[]", JSON.stringify({ base, token: " " }),
    JSON.stringify({ base: "http://localhost/api/v1", token: "sample-token" }),
    JSON.stringify({ base: "HTTPS://DEMO.EXAMPLE/api/v1", token: "sample-token" }),
    JSON.stringify({ base: "https://user@demo.example/api/v1", token: "sample-token" }),
    JSON.stringify({ base, token: "invalid\nheader" }),
  ]) {
    const storage = memory([[sessionKey, raw]]);
    assert.equal(await createSessionStore(storage).restore(), null);
    assert.equal(storage.data.has(sessionKey), false);
  }
  const storage = memory();
  const store = createSessionStore(storage);
  await assert.rejects(store.write("http://localhost/api/v1", "sample-token"), /Invalid session/);
  await assert.rejects(store.write(base, ""), /Invalid session/);
  assert.equal(storage.data.size, 0);
});

test("queues a new write after a pending write and sign-out", async () => {
  const storage = memory();
  const events: string[] = [];
  const gate = Promise.withResolvers<void>();
  const started = Promise.withResolvers<void>();
  const store = createSessionStore({
    ...storage,
    save: async (key, value) => {
      const props = JSON.parse(value);
      events.push(props.base);
      if (props.base === base) {
        started.resolve();
        await gate.promise;
      }
      await storage.save(key, value);
    },
    drop: async (key) => {
      events.push("clear");
      await storage.drop(key);
    },
  });
  const first = store.write(base, "first-token");
  const clearing = store.clear();
  const afterClear = store.restore();
  const second = store.write(other, "second-token");
  await started.promise;
  assert.deepEqual(events, [base]);
  gate.resolve();
  await Promise.all([first, clearing, second]);
  assert.equal(await afterClear, null);
  assert.deepEqual(events, [base, "clear", other]);
  assert.deepEqual(await store.restore(), { base: other, token: "second-token" });
});

test("invalidates stale credentials and recovers the queue after a failed write", async () => {
  const storage = memory();
  await createSessionStore(storage).write(base, "old-token");
  let failed = false;
  const store = createSessionStore({
    ...storage,
    save: async (key, value) => {
      if (!failed) {
        failed = true;
        throw new Error("Storage write failed");
      }
      await storage.save(key, value);
    },
  });
  await assert.rejects(store.write(other, "new-token"), /Could not save session/);
  assert.equal(await createSessionStore(storage).restore(), null);
  await store.write(other, "fresh-token");
  assert.deepEqual(await store.restore(), { base: other, token: "fresh-token" });
});

test("overwrites the record when deletion fails and reports total storage failure", async () => {
  const storage = memory();
  const drop = async () => { throw new Error("Storage deletion failed"); };
  const store = createSessionStore({ ...storage, drop });
  await store.write(base, "first-token");
  await store.clear();
  assert.equal(await createSessionStore(storage).restore(), null);
  await store.write(base, "second-token");
  const unavailable = createSessionStore({
    ...storage, drop,
    save: async () => { throw new Error("Storage overwrite failed"); },
  });
  await assert.rejects(unavailable.clear(), /Storage overwrite failed/);
});
