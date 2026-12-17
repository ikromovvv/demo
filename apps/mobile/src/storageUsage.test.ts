import assert from "node:assert/strict";
import { test } from "node:test";
import { formatStorageBytes, storageRows } from "./account/storageMeters.ts";
import { translate } from "./i18n.ts";
import { enabledLanguages } from "./locale.ts";

const legacy = { used: 1024, limit: 2048, warn: false, full: false };

test("old entitlements report raw demo usage without inventing counts or types", () => {
  assert.deepEqual(storageRows({ storage: legacy }), [{
    type: "raw", count: null, known_bytes: 1024, unknown_count: 0, limit_bytes: 2048, warn: false, full: false,
  }]);
  assert.deepEqual(storageRows(null), []);
});

test("new entitlements prefer typed usage and preserve unknown sizes and unset limits", () => {
  const storage_by_type = {
    raw: { count: 3, known_bytes: 2048, unknown_count: 0, limit_bytes: 2048, warn: true, full: true },
    replay: { count: 2, known_bytes: 0, unknown_count: 2, limit_bytes: null, warn: false, full: false },
    mp4: { count: 1, known_bytes: 512, unknown_count: 0, limit_bytes: 1024, warn: false, full: false },
  };
  assert.deepEqual(storageRows({ storage: legacy, storage_by_type }), [
    { ...storage_by_type.raw, type: "raw" },
    { ...storage_by_type.replay, type: "replay" },
    { ...storage_by_type.mp4, type: "mp4" },
  ]);
});

test("storage size uses regional formatting and status labels ship in eight languages", () => {
  const format = (n: number, options?: Intl.NumberFormatOptions) => new Intl.NumberFormat("de", options).format(n);
  assert.equal(formatStorageBytes(0, format), "0 B");
  assert.equal(formatStorageBytes(1023, format), "1.023 B");
  assert.equal(formatStorageBytes(1536, format), "1,5 KiB");
  assert.equal(formatStorageBytes(2 * 1024 ** 3, format), "2 GiB");
  for (const key of ["storage.noLimit", "storage.full", "storage.warn", "storage.replayHint"] as const) {
    assert.equal(new Set(enabledLanguages.map((lang) => translate(lang)(key))).size, 8);
  }
});
