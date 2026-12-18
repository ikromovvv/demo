const {test} = require("node:test");
const assert = require("node:assert/strict");
const {playbackDelay, nextPollMs} = require("../lib/playbackRetry.ts");
test("player respects retry-after and never loops or retries private denials", () => {
  assert.equal(playbackDelay(429,0,17),17000);
  assert.equal(playbackDelay(429,1),60000);
  for (const status of [401,403,404]) assert.equal(playbackDelay(status,0),null);
  for (const status of [0,429,503]) assert.equal(playbackDelay(status,2),null);
  assert.ok(playbackDelay(503,1)>playbackDelay(503,0));
});
test("pending exports back off and reset when state changes", () => {
  assert.deepEqual([0,1,2,3,500].map(n=>nextPollMs(false,n)),[15000,30000,60000,60000,60000]);
  assert.equal(nextPollMs(true,0),8000);
});
