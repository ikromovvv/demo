import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, type MatchListItem } from "./api.ts";
import { createMatchHistory, filterMatchHistory, type MatchHistory } from "./matchHistory.ts";

const tick = () => new Promise<void>((resolve) => setImmediate(resolve));
const ids = (start: number, size: number) => Array.from({ length: size }, (_, i) => start - i);
const fixtureRow = (id: number): MatchListItem => ({
  id, map_name: "de_mirage", rounds_played: 24, teams: [], created_at: "2026-12-17T00:00:00Z",
  played_at: null, verification: "verified", top_highlights: {}, mine: null, demo: { source: id % 2 ? "faceit" : "manual_upload" },
});
type TestContext = Parameters<Parameters<typeof test>[1]>[0];

function setup(t: TestContext, timeout?: number) {
  const api = new Api("https://demo.example", "old");
  const calls: { url: URL; signal?: AbortSignal | null; respond: (res: Response) => void }[] = [];
  t.mock.method(globalThis, "fetch", (url: string, init?: RequestInit) =>
    new Promise<Response>((respond) => calls.push({ url: new URL(url), signal: init?.signal, respond })));
  let snapshot!: MatchHistory;
  const history = createMatchHistory(api, (update) => { snapshot = update; }, timeout);
  t.after(history.close);
  function page(index: number, items: number[], more: boolean, count?: number) {
    // The client only reads the hint. It must request the next page on its configured server.
    calls[index].respond(Response.json({
      results: items.map(fixtureRow), count, next: more ? "https://other.example/unused" : null,
    }));
  }
  return {
    api, history, calls, page, latest: () => snapshot,
    loaded: () => snapshot.rows?.map(({ id }) => id).sort((a, b) => b - a),
    requests: () => calls.map(({ url }) => [url.origin, url.searchParams.get("page")]),
  };
}

for (const total of [21, 41]) {
  test(`gets all ${total} matches with one explicit request per older page`, async (t) => {
    const { history, page, latest, loaded, requests } = setup(t);
    history.refresh();
    page(0, ids(total, 20), true);
    await tick();
    assert.equal(loaded()?.length, 20);
    assert.equal(requests().length, 1);
    history.loadMore();
    history.loadMore();
    page(1, ids(total - 20, Math.min(20, total - 20)), total > 40);
    await tick();
    assert.equal(requests().length, 2);
    if (total > 40) {
      history.loadMore();
      page(2, [1], false);
      await tick();
    }
    history.loadMore();
    assert.deepEqual(loaded(), ids(total, total));
    assert.equal(latest().hasMore, false);
    assert.deepEqual(requests(), (total > 40 ? ["1", "2", "3"] : ["1", "2"]).map((n) => ["https://demo.example", n]));
  });
}

test("live head refresh preserves history and overlapping next pages collapse by ID", async (t) => {
  const { history, page, loaded, requests, latest } = setup(t);
  history.refresh();
  page(0, ids(41, 20), true);
  await tick();
  history.loadMore();
  page(1, ids(21, 20), true);
  await tick();
  history.refresh();
  page(2, ids(42, 20), true);
  await tick();
  assert.deepEqual(loaded(), ids(42, 41));
  assert.deepEqual(requests().map((r) => r[1]), ["1", "2", "1"]);
  history.loadMore();
  page(3, [2, 1], false);
  await tick();
  assert.equal(latest().hasMore, false);
  assert.deepEqual(loaded(), ids(42, 42));
});

test("disjoint new head keeps history visible and resets the offset to fill the gap", async (t) => {
  const { history, page, loaded, latest, requests } = setup(t);
  history.refresh();
  page(0, ids(21, 20), true);
  await tick();
  history.loadMore();
  page(1, [1], false);
  await tick();
  history.refresh(true);
  page(2, ids(50, 20), true);
  await tick();
  assert.deepEqual(loaded(), [...ids(50, 20), ...ids(21, 21)]);
  assert.equal(latest().hasMore, true);
  history.loadMore();
  page(3, ids(30, 20), true);
  await tick();
  assert.deepEqual(loaded(), ids(50, 50));
  assert.equal(requests()[3][1], "2");
});

test("a stale offset 404 refreshes the first page once and reopens page two", async (t) => {
  const { history, page, calls, requests, loaded } = setup(t);
  history.refresh();
  page(0, [4, 3], true);
  await tick();
  history.loadMore();
  page(1, [2], true);
  await tick();
  history.loadMore();
  calls[2].respond(Response.json({}, { status: 404 }));
  await tick();
  assert.deepEqual(requests().map((r) => r[1]), ["1", "2", "3", "1"]);
  page(3, [4, 3], true);
  await tick();
  assert.deepEqual(loaded(), [4, 3, 2]);
  history.loadMore();
  assert.equal(requests()[4][1], "2");
  page(4, [2, 1], false);
  await tick();
  assert.deepEqual(loaded(), [4, 3, 2, 1]);
});

test("empty filters apply only to loaded rows", () => {
  const rows = [fixtureRow(2), fixtureRow(4)];
  assert.deepEqual(filterMatchHistory(rows, "faceit"), []);
  assert.deepEqual(filterMatchHistory(rows, "all"), rows);
  assert.deepEqual(filterMatchHistory(rows, "other"), rows);
});

test("network errors and timeouts keep history and retry the same page", async (t) => {
  const { history, page, calls, latest, loaded } = setup(t, 20);
  history.refresh();
  page(0, [3, 2], true);
  await tick();
  history.loadMore();
  calls[1].respond(Response.json({}, { status: 503 }));
  await tick();
  assert.equal(latest().moreFailed, true);
  assert.deepEqual(loaded(), [3, 2]);
  history.loadMore();
  await new Promise((resolve) => setTimeout(resolve, 30));
  assert.equal(calls[2].signal?.aborted, true);
  assert.equal(latest().moreFailed, true);
  assert.deepEqual(loaded(), [3, 2]);
  page(2, [99], false);
  await tick();
  assert.deepEqual(loaded(), [3, 2]);
  history.loadMore();
  assert.equal(calls[3].url.searchParams.get("page"), "2");
  page(3, [1], false);
  await tick();
  assert.deepEqual(loaded(), [3, 2, 1]);
});

test("manual refresh failure preserves loaded rows and late responses cannot update a replaced account", async (t) => {
  const { history, api, page, calls, latest, loaded } = setup(t);
  history.refresh();
  page(0, [3, 2], true);
  await tick();
  history.refresh(true);
  calls[1].respond(Response.json({}, { status: 502 }));
  await tick();
  assert.equal(latest().loadFailed, true);
  assert.deepEqual(loaded(), [3, 2]);
  history.loadMore();
  let expired = 0;
  api.onExpired = () => { expired++; };
  api.token = "new";
  history.refresh(true);
  history.close();
  assert.equal(calls.length, 3);
  assert.equal(calls[2].signal?.aborted, true);
  calls[2].respond(Response.json({}, { status: 401 }));
  await tick();
  assert.equal(expired, 0);
  assert.deepEqual(loaded(), [3, 2]);
});

test("a disjoint head keeps the initial page while queued refreshes share one request", async (t) => {
  const { history, page, calls, requests, loaded } = setup(t);
  history.refresh();
  history.refresh();
  history.refresh();
  assert.equal(calls.length, 1);
  page(0, ids(21, 20), true);
  await tick();
  assert.equal(calls.length, 2);
  page(1, ids(50, 20), true);
  await tick();
  assert.deepEqual(loaded(), [...ids(50, 20), ...ids(21, 20)]);
  history.loadMore();
  assert.deepEqual(requests().map((r) => r[1]), ["1", "1", "2"]);
});

test("a match prepended at the page boundary keeps the twentieth row visible", async (t) => {
  const { history, page, loaded, requests } = setup(t);
  history.refresh();
  page(0, ids(20, 20), false, 20);
  await tick();
  history.refresh(true);
  page(1, ids(21, 20), true, 21);
  await tick();
  assert.deepEqual(loaded(), ids(21, 21));
  assert.deepEqual(requests().map((request) => request[1]), ["1", "1"]);
});

for (const priorMore of [false, true]) {
  test(`head count detects an older insertion after page two (previous hasMore=${priorMore})`, async (t) => {
    const { history, page, loaded, latest, requests } = setup(t);
    const count = priorMore ? 41 : 21;
    history.refresh();
    page(0, ids(50, 20), true, count);
    await tick();
    history.loadMore();
    page(1, priorMore ? ids(30, 20) : [30], priorMore, count);
    await tick();
    assert.equal(latest().hasMore, priorMore);
    history.refresh();
    page(2, ids(50, 20), true, count + 1);
    await tick();
    assert.equal(latest().hasMore, true);
    history.loadMore();
    assert.equal(requests()[3][1], "2");
    page(3, priorMore ? [99, ...ids(30, 19)] : [30, 29], priorMore, count + 1);
    await tick();
    assert.ok(loaded()?.includes(priorMore ? 99 : 29));
    assert.equal(latest().hasMore, priorMore);
  });
}

test("a count observed on the last page cannot hide an insertion on page two", async (t) => {
  const { history, page, loaded, latest, requests } = setup(t);
  const original = ids(41, 41);
  history.refresh();
  page(0, original.slice(0, 20), true, 41);
  await tick();
  history.loadMore();
  page(1, original.slice(20, 40), true, 41);
  await tick();

  const updated = original.toSpliced(28, 0, 99);
  history.loadMore();
  page(2, updated.slice(40), false, 42);
  await tick();
  assert.deepEqual(loaded(), original);
  assert.equal(latest().hasMore, false);

  history.refresh(true);
  page(3, updated.slice(0, 20), true, 42);
  await tick();
  assert.equal(latest().hasMore, true);
  history.loadMore();
  assert.equal(requests()[4][1], "2");
  page(4, updated.slice(20, 40), true, 42);
  await tick();
  assert.deepEqual(loaded(), [99, ...original]);
});
