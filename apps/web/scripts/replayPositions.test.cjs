const assert = require("node:assert/strict");
const { test } = require("node:test");
const { API_URL, getPositions } = require("../lib/api.ts");

test("a new replay selection can cancel its previous round request", async (t) => {
  const controller = new AbortController();
  const mock = t.mock.method(globalThis, "fetch", (url, options) => {
    if (url.endsWith("round=2")) return Promise.resolve(Response.json({ round: 2 }));
    return new Promise((_, reject) => {
      options.signal.addEventListener("abort", () => reject(options.signal.reason), { once: true });
    });
  });
  const stale = getPositions("12", 1, controller.signal);
  const cancelled = assert.rejects(stale, { name: "AbortError" });
  controller.abort();
  assert.deepEqual(await getPositions("12", 2), { round: 2 });
  await cancelled;
  assert.equal(mock.mock.calls[0].arguments[0], `${API_URL}/matches/12/positions?round=1`);
  assert.equal(mock.mock.calls[0].arguments[1].signal, controller.signal);
});
