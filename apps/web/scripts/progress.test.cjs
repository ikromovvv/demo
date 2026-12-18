const { test } = require("node:test");
const assert = require("node:assert/strict");
const { faceitCardStats, mergeDemos, mergeHistory, refreshOnFocus } = require("../lib/progress.ts");
const { demoProgress } = require("../lib/api.ts");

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

test("FACEIT cards preserve observed zeros and leave unknown or invalid values blank", () => {
  assert.deepEqual(faceitCardStats({ finished_at: 1700000000, kills: 0, deaths: 8, assists: 2 }), {
    date: "2023-11-14T22:13:20.000Z", mine: { kills: 0, deaths: 8, assists: 2, rating: null },
  });
  assert.deepEqual(faceitCardStats({ finished_at: null, kills: null, deaths: 0, assists: null }), {
    date: null, mine: { kills: null, deaths: 0, assists: null, rating: null },
  });
  for (const finished_at of [null, 0, -1, "1700000000", Infinity, NaN, Number.MAX_SAFE_INTEGER]) {
    assert.deepEqual(faceitCardStats({ finished_at, kills: null, deaths: null, assists: null }), { date: null, mine: null });
  }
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
