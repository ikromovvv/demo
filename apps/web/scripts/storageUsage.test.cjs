const assert = require("node:assert/strict");
const { test } = require("node:test");
const { storageQuota, storageSize, storageUsageRows } = require("../lib/storageUsage.ts");

const usage = { count: 3, known_bytes: 2048, unknown_count: 0, limit_bytes: 4096, warn: false, full: false };

test("storage rows keep legacy responses compatible and order each type once", () => {
  assert.deepEqual(storageUsageRows(undefined), []);
  assert.deepEqual(
    storageUsageRows({ mp4: usage, replay: usage, raw: usage }).map(({ category }) => category),
    ["raw", "replay", "mp4"],
  );
});

test("unknown sizes retain a known subtotal and avoid a misleading progress bar", () => {
  assert.deepEqual(storageQuota({ ...usage, unknown_count: 2, warn: true }), {
    size: "known", progress: null, status: "warn",
  });
  assert.deepEqual(storageQuota({ ...usage, unknown_count: 3, known_bytes: 0 }), {
    size: "unknown", progress: null, status: null,
  });
});

test("unset limits avoid a progress bar and usage above a configured limit clamps", () => {
  assert.equal(storageQuota({ ...usage, limit_bytes: null }).progress, null);
  assert.equal(storageQuota({ ...usage, limit_bytes: 0 }).progress, null);
  assert.deepEqual(storageQuota(usage).progress, { limit: 4096, used: 2048, percent: 50 });
  assert.deepEqual(storageQuota({ ...usage, known_bytes: 8192, full: true, warn: true }), {
    size: "total", progress: { limit: 4096, used: 4096, percent: 100 }, status: "full",
  });
});

test("localized byte formatting preserves small exports and binary unit values", () => {
  const number = (n, options) => new Intl.NumberFormat("de", options).format(n);
  assert.equal(storageSize(0, number), "0 B");
  assert.equal(storageSize(500, number), "500 B");
  assert.equal(storageSize(1536, number), "1,5 KiB");
  assert.equal(storageSize(5 * 1024 ** 3, number), "5 GiB");
});
