const assert = require("node:assert/strict");
const { test } = require("node:test");
const { isClipSessionCurrent, queueMissingClips, renderRequestErrorKey } = require("../lib/clipQueue.ts");

test("a token change stops paid clip creation before the tab receives its storage event", async () => {
  const session = { token: "previous", wake() {} };
  let token = session.token;
  const current = () => isClipSessionCurrent(session, session, token);
  const requests = [];
  let finish;
  const batch = queueMissingClips([1, 2], current, () => true, (round) => {
    requests.push({ round, token });
    return new Promise((resolve) => { finish = resolve; });
  });

  token = "replacement";
  finish("stale refusal");
  assert.equal(await batch, null);
  assert.deepEqual(requests, [{ round: 1, token: "previous" }]);
});

test("a replacement match invalidates a clip batch even when the login token is unchanged", async () => {
  const session = { token: "same", wake() {} };
  let active = session;
  const calls = [];
  const current = () => isClipSessionCurrent(session, active, session.token);
  const batch = queueMissingClips([1, 2, 3], current, (round) => round > 1, async (round) => {
    calls.push(round);
    active = { ...session };
    return null;
  });

  assert.equal(await batch, null);
  assert.deepEqual(calls, [2]);
});

test("the current clip batch reports the first refusal and skips already queued rounds", async () => {
  const calls = [];
  const result = await queueMissingClips([1, 2, 3], () => true, (round) => round > 1, async (round) => {
    calls.push(round);
    return "Queue full";
  });
  assert.equal(result, "Queue full");
  assert.deepEqual(calls, [2]);
});

test("a refused clip renders the translated capacity message through the API error code", async (t) => {
  const { requestClip } = require("../lib/api.ts");
  t.mock.method(globalThis, "fetch", async () => Response.json({
    code: "operator_capacity_unavailable",
    detail: "Server fallback",
  }, { status: 400 }));
  await assert.rejects(requestClip("42", { kind: "round" }), (error) => {
    assert.equal(renderRequestErrorKey(error), "clip.capacityUnavailable");
    return true;
  });
  assert.equal(renderRequestErrorKey(new Error("Unrelated network error")), undefined);
});
