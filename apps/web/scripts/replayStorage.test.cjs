const assert = require("node:assert/strict");
const { test } = require("node:test");
const { getPositions, getHeatmap, getUtility } = require("../lib/api.ts");
const { replayStorageErrorKey } = require("../lib/replayStorage.ts");

test("replay endpoints preserve quota status, code and caller cancellation", async (t) => {
  const controller = new AbortController();
  let code;
  t.mock.method(globalThis, "fetch", async (_url, init) => {
    assert.equal(init.signal, controller.signal);
    return Response.json({ code, detail: "Fallback" }, { status: 403 });
  });
  for (const [reason, key] of [
    ["replay_storage_full", "replayStorage.full"],
    ["replay_storage_unknown", "replayStorage.unknown"],
    ["permission_denied", undefined],
  ]) {
    code = reason;
    for (const request of [
      () => getPositions("42", 2, controller.signal),
      () => getHeatmap("42", "123", "T", controller.signal),
      () => getUtility("42", controller.signal),
    ]) {
      await assert.rejects(request, (error) => {
        assert.equal(replayStorageErrorKey(error), key);
        return true;
      });
    }
  }
  assert.equal(replayStorageErrorKey(Object.assign(new Error(), { code, status: 404 })), undefined);
});
