const { test } = require("node:test");
const assert = require("node:assert/strict");
const { faceitMatchDate, mergeDemos, mergeHistory, refreshOnFocus } = require("../lib/progress.ts");
const { demoProgress, importFaceitMatch, listFaceitMatches } = require("../lib/api.ts");

test("fallback imports refresh on return and remove the handler on unmount", () => {
  const target = new EventTarget();
  let calls = 0;
  const dispose = refreshOnFocus(target, () => { calls++; });
  target.dispatchEvent(new Event("focus"));
  dispose();
  target.dispatchEvent(new Event("focus"));
  assert.equal(calls, 1);
});

test("new first pages retain unfinished work and errors cannot erase imports", () => {
  const busy = { id: 1, status: "parsing" };
  const next = { id: 2, status: "analyzed" };
  assert.deepEqual(mergeDemos([busy, {id: 3, status: "failed"}], [next]), [busy, next]);
  const row = { faceit_match_id: "f", import_state: "importing" };
  for (const page of [{results: [], error: "unavailable"}, {results: []}, {results: [{...row, import_state:null}]}]) {
    assert.deepEqual(mergeHistory([row], page), [row]);
  }
  const done = {...row, match_id: 9, import_state: null};
  assert.deepEqual(mergeHistory([row], {results:[done]}), [done]);
});

test("FACEIT history only displays reported dates", () => {
  for (const timestamp of [null, 0, -1, Infinity, 1e20]) assert.equal(faceitMatchDate(timestamp), null);
  assert.equal(faceitMatchDate(1760000000), "2025-10-09T08:53:20.000Z");
});

test("FACEIT history opts in to nullable stats", async t => {
  const row = { match_id: null, score: null, won: null, kills: 0, deaths: null, assists: null, finished_at: null };
  t.mock.method(globalThis, "fetch", async url => {
    assert.ok(url.endsWith("/faceit/matches?sparse=1"));
    return Response.json({ results: [row], linked: true });
  });
  assert.deepEqual(await listFaceitMatches(), { results: [row], linked: true });
});

test("FACEIT imports accept only a confirmed download or an existing upload", async t => {
  const id = "1-00000000-0000-0000-0000-000000000001";
  let result = { state: "importing" };
  const request = t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.ok(url.endsWith(`/faceit/matches/${id}/import`));
    assert.equal(init.method, "POST");
    return Response.json(result);
  });
  assert.deepEqual(await importFaceitMatch(id), { state: "importing" });
  result = { state: "done" };
  assert.deepEqual(await importFaceitMatch(id, true), { state: "done" });
  assert.equal(request.mock.calls[0].arguments[1].body, undefined);
  assert.deepEqual(JSON.parse(request.mock.calls[1].arguments[1].body), { automatic: true });
  assert.equal(request.mock.calls[1].arguments[1].headers["Content-Type"], "application/json");
  result = { state: "invalid" };
  await assert.rejects(importFaceitMatch(id), /Unexpected FACEIT import status/);
  assert.equal(request.mock.callCount(), 3);
});

test("one cancellable request polls a batch", async t => {
  const signal = new AbortController().signal;
  const fetch = t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.ok(url.endsWith("/demos/progress?ids=4,5,6"));
    assert.equal(init.signal, signal);
    assert.equal(init.cache, "no-store");
    return Response.json({results:[]});
  });
  await demoProgress([4,5,6], signal);
  assert.equal(fetch.mock.callCount(), 1);
});

test("slow or throttled queues back off and a state change resets the delay", async t => {
  const { nextPollDelay } = require("../lib/progress.ts");
  assert.equal(nextPollDelay(2000, false), 4000);
  assert.equal(nextPollDelay(30000, false), 30000);
  assert.equal(nextPollDelay(30000, false, { status: 503 }), 60000);
  assert.equal(nextPollDelay(30000, true), 2000);
  t.mock.method(globalThis, "fetch", async () => Response.json({}, { status: 429, headers: { "Retry-After": "95" } }));
  await assert.rejects(demoProgress([1], new AbortController().signal), err => nextPollDelay(2000, false, err) === 95000);
});
