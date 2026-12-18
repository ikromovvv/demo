const { test } = require("node:test");
const assert = require("node:assert/strict");
const { claimFaceitImport, newestFaceitImport } = require("../lib/faceit-auto.ts");

const match = (faceit_match_id, finished_at, state = {}) => ({
  faceit_match_id, finished_at, match_id: null, import_state: null, ...state,
});

test("automatic FACEIT import requires a server opt-in and picks only the newest dated match", () => {
  const older = match("older", 100);
  const latest = match("latest", 200);
  const history = { linked: true, auto_import_enabled: true, results: [older, match("unknown", null), latest] };
  assert.deepEqual(newestFaceitImport(history), { id: "latest", finishedAt: 200 });
  for (const overrides of [
    { auto_import_enabled: false }, { auto_import_enabled: undefined }, { downloads_available: false },
    { linked: false }, { error: "unavailable" },
    { results: [older, { ...latest, match_id: 9 }] },
    { results: [older, { ...latest, import_state: "importing" }] },
    { results: [older, { ...latest, import_state: "failed" }] },
    { results: [match("unknown", null), match("invalid", Infinity)] },
  ]) assert.equal(newestFaceitImport({ ...history, ...overrides }), null);
});

test("automatic import reserves one attempt across tabs and remounts even after a denied download", async () => {
  const values = new Map();
  const storage = { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) };
  const held = new Set();
  const locks = {
    async request(key, options, work) {
      assert.equal(options.ifAvailable, true);
      if (held.has(key)) return work(null);
      held.add(key);
      try { return await work({ name: key }); }
      finally { held.delete(key); }
    },
  };
  let reject;
  let requests = 0;
  const claim = (id, time, isCurrent, submit = async () => ++requests) =>
    claimFaceitImport(id, time, storage, locks, () => isCurrent, submit);
  const firstTab = claim(1, 200, true, () => {
    requests++;
    return new Promise((resolve, fail) => { reject = fail; });
  });
  assert.equal(await claim(1, 200, true), undefined);
  reject(Object.assign(new Error("Downloads scope unavailable"), { code: "downloads_scope" }));
  await assert.rejects(firstTab, { code: "downloads_scope" });
  assert.equal(await claim(1, 200, true), undefined);
  assert.equal(await claim(1, 100, true), undefined);
  assert.equal(await claim(1, 300, false), undefined);
  assert.equal(requests, 1);
  assert.equal(await claim(1, 300, true), 2);
  assert.equal(await claim(2, 200, true), 3);
});
