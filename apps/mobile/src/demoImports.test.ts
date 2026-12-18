import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, type Demo } from "./api.ts";
import { createDemoImports, importedMatchId, type DemoImportsSnapshot } from "./demoImports.ts";

const row = (id: number, status: string, match_id: number | null = null): Omit<Demo, "original_name"> => ({
  id, status, match_id, error: "",
});
type Read = (path: string, signal: AbortSignal | undefined) => unknown;
function deferred<T>() {
  let resolve!: (value: T) => void;
  return { promise: new Promise<T>((done) => { resolve = done; }), resolve };
}

function fixture(read: Read, timeoutMs?: number) {
  const api = new Api("https://demo.example.com", "original");
  const requests: { path: string; method?: string; signal?: AbortSignal }[] = [];
  const updates: DemoImportsSnapshot[] = [];
  let matches = 0;
  api.call = async <T>(path: string, _body?: unknown, method?: string, signal?: AbortSignal) => {
    requests.push({ path, method, signal });
    return (await read(path, signal)) as T;
  };
  const panel = createDemoImports(api, (snapshot) => updates.push(snapshot), () => { matches++; }, timeoutMs);
  return { api, requests, panel, updates, latest: () => updates.at(-1), matches: () => matches };
}

test("only active and visible IDs are polled, and a finished demo opens its match", async () => {
  const f = fixture((path) => path === "/demos"
    ? { results: [row(7, "parsing"), row(2, "failed"), row(3, "downloaded"), row(4, "analyzed", 400)] }
    : { results: [{ id: 7, status: "analyzed", match_id: 700, error: "" }] });
  await f.panel.resume();
  await f.panel.poll();
  assert.deepEqual(f.requests.map(({ path }) => path), ["/demos", "/demos/progress?ids=7,3"]);
  assert.deepEqual(f.latest()?.rows, [row(7, "analyzed", 700), row(2, "failed"), row(4, "analyzed", 400)]);
  assert.equal(importedMatchId(f.latest()!.rows![0]), 700);
  assert.equal(importedMatchId(row(9, "parsing", 900)), null);
  assert.equal(f.matches(), 1);
  await f.panel.poll();
  assert.equal(f.requests.length, 2);
});

test("retry is limited to a present failed demo and rejects simultaneous taps", async () => {
  const next = deferred<ReturnType<typeof row>>();
  const f = fixture((path) => path === "/demos" ? { results: [row(2, "failed"), row(3, "parsing")] } : next.promise);
  await f.panel.resume();
  await f.panel.retry(3);
  await f.panel.retry(99);
  const retry = f.panel.retry(2);
  await f.panel.retry(2);
  await f.panel.poll();
  assert.equal(f.latest()?.retryId, 2);
  assert.deepEqual(f.requests.map(({ path, method }) => [path, method]), [
    ["/demos", "GET"], ["/demos/2/reprocess", "POST"],
  ]);
  next.resolve(row(2, "downloaded"));
  await retry;
  assert.equal(f.latest()?.rows?.[0].status, "downloaded");
  assert.equal(f.latest()?.retryId, null);
});

test("background aborts a progress read, resume reloads, and closed views ignore late replies", async () => {
  const progress = deferred<{ results: ReturnType<typeof row>[] }>();
  const reload = deferred<{ results: ReturnType<typeof row>[] }>();
  let loads = 0;
  const f = fixture((path) => path === "/demos"
    ? ++loads === 1 ? { results: [row(7, "parsing")] } : reload.promise
    : progress.promise);
  await f.panel.resume();
  const pending = f.panel.poll();
  f.panel.pause();
  assert.equal(f.requests[1].signal?.aborted, true);
  await f.panel.poll();
  await f.panel.retry(7);
  assert.equal(f.requests.length, 2);
  const refreshing = f.panel.resume();
  await pending;
  progress.resolve({ results: [row(7, "analyzed", 700)] });
  assert.equal(f.matches(), 0);
  f.panel.close();
  assert.equal(f.requests[2].signal?.aborted, true);
  const publications = f.updates.length;
  await refreshing;
  reload.resolve({ results: [row(7, "analyzed", 700)] });
  assert.equal(f.updates.length, publications);
});

test("an account switch discards a late retry response and cannot dispatch another read", async () => {
  const next = deferred<ReturnType<typeof row>>();
  const f = fixture((path) => path === "/demos" ? { results: [row(2, "failed")] } : next.promise);
  await f.panel.resume();
  const pending = f.panel.retry(2);
  f.api.token = "replacement";
  const publications = f.updates.length;
  next.resolve(row(2, "analyzed", 21));
  await pending;
  await f.panel.refresh();
  assert.equal(f.updates.length, publications);
  assert.equal(f.requests.length, 2);
  assert.equal(f.matches(), 0);
});

test("offline progress keeps the list, stops polling, and refresh recovers", async () => {
  let current = row(1, "parsing");
  const f = fixture((path) => {
    if (path === "/demos") return { results: [current] };
    throw new Error("offline");
  });
  await f.panel.resume();
  await f.panel.poll();
  assert.equal(f.latest()?.loadFailed, true);
  assert.deepEqual(f.latest()?.rows, [current]);
  await f.panel.poll();
  assert.equal(f.requests.length, 2);
  current = row(1, "analyzed", 10);
  await f.panel.refresh();
  assert.equal(f.latest()?.loadFailed, false);
  assert.deepEqual(f.latest()?.rows, [current]);
  assert.equal(f.matches(), 1);
});

test("a failed retry reports the row error without replacing the original demo", async () => {
  const failed = row(5, "failed");
  const f = fixture((path) => path === "/demos" ? { results: [failed] } : row(88, "analyzed", 71));
  await f.panel.resume();
  await f.panel.retry(5);
  assert.equal(f.latest()?.retryFailedId, 5);
  assert.deepEqual(f.latest()?.rows, [failed]);
  assert.equal(f.matches(), 0);
  await f.panel.refresh();
  assert.equal(f.latest()?.retryFailedId, null);
});

for (const operation of ["refresh", "progress", "retry"] as const) {
  test(`a timed-out ${operation} releases busy, allows refresh and ignores a late response`, async () => {
    const late = deferred<unknown>();
    let timeout = false;
    const status = operation === "retry" ? "failed" : "parsing";
    const f = fixture(() => timeout ? late.promise : { results: [{ ...row(1, status), original_name: "private-file.dem" }] }, 10);
    await f.panel.resume();
    assert.deepEqual(f.latest()?.rows, [row(1, status)]);
    timeout = true;
    await (operation === "refresh" ? f.panel.refresh() : operation === "progress" ? f.panel.poll() : f.panel.retry(1));
    assert.equal(f.latest()?.busy, null);
    assert.equal(f.requests.at(-1)?.signal?.aborted, true);
    assert.equal(f.requests.length, 2);
    assert.equal(f.latest()?.loadFailed, operation !== "retry");
    assert.equal(f.latest()?.retryFailedId, operation === "retry" ? 1 : null);
    timeout = false;
    await f.panel.refresh();
    const publications = f.updates.length;
    late.resolve(operation === "retry" ? row(1, "analyzed", 5) : { results: [row(1, "analyzed", 5)] });
    await Promise.resolve();
    await Promise.resolve();
    assert.deepEqual(f.latest()?.rows, [row(1, status)]);
    assert.equal(f.latest()?.loadFailed, false);
    assert.equal(f.latest()?.retryFailedId, null);
    assert.equal(f.updates.length, publications);
  });
}
