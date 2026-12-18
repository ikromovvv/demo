import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import test from "node:test";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { withReleaseIdentifiers } = require("../release-config.cjs");

const identifiers = {
  DEMOLENS_ANDROID_PACKAGE: "test.example.release_app",
  DEMOLENS_IOS_BUNDLE_IDENTIFIER: "test.example.release-app",
  DEMOLENS_EAS_PROJECT_ID: "12345678-1234-4234-8234-123456789abc",
};
const release = { ...identifiers, DEMOLENS_MOBILE_RELEASE: "1" };

test("development retains the default config even when release identifiers exist", () => {
  const config = { name: "DemoLens", ios: { supportsTablet: true } };
  assert.equal(withReleaseIdentifiers(config, identifiers), config);
  assert.equal(withReleaseIdentifiers(config, { ...identifiers, DEMOLENS_MOBILE_RELEASE: "0" }), config);
});

test("release resolves identifiers without dropping config or mutating defaults", () => {
  const config = {
    android: { adaptiveIcon: { backgroundColor: "#fff" } },
    ios: { supportsTablet: true },
    extra: { eas: { sample: true } },
  };
  assert.deepEqual(withReleaseIdentifiers(config, release), {
    android: { ...config.android, package: identifiers.DEMOLENS_ANDROID_PACKAGE },
    ios: { ...config.ios, bundleIdentifier: identifiers.DEMOLENS_IOS_BUNDLE_IDENTIFIER },
    extra: { eas: { sample: true, projectId: identifiers.DEMOLENS_EAS_PROJECT_ID } },
  });
  assert.deepEqual(config.extra, { eas: { sample: true } });
});

test("release rejects incomplete or malformed configuration by field name", () => {
  assert.throws(() => withReleaseIdentifiers({}, { DEMOLENS_MOBILE_RELEASE: "1" }), {
    message: /Missing DEMOLENS_ANDROID_PACKAGE[\s\S]+Missing DEMOLENS_IOS_BUNDLE_IDENTIFIER[\s\S]+Missing DEMOLENS_EAS_PROJECT_ID/,
  });
  for (const [name, value] of Object.entries({
    DEMOLENS_ANDROID_PACKAGE: "test.42app",
    DEMOLENS_IOS_BUNDLE_IDENTIFIER: "test.example.release_app",
    DEMOLENS_EAS_PROJECT_ID: "dummy-private-value",
  })) {
    assert.throws(() => withReleaseIdentifiers({}, { ...release, [name]: value }), {
      message: `Invalid ${name}`,
    });
  }
  assert.throws(() => withReleaseIdentifiers({}, { ...release, DEMOLENS_MOBILE_RELEASE: "true" }), /0 or 1/);
});

test("the offline check returns a nonzero status without printing values", () => {
  const script = new URL("../release-config.cjs", import.meta.url);
  const run = (env: Record<string, string>) =>
    spawnSync(process.execPath, [fileURLToPath(script)], { env: { ...process.env, ...env }, encoding: "utf8" });
  assert.equal(run({ ...identifiers, DEMOLENS_MOBILE_RELEASE: "" }).status, 0);
  const invalidMode = run({ ...identifiers, DEMOLENS_MOBILE_RELEASE: "true" });
  assert.equal(invalidMode.status, 1);
  assert.match(invalidMode.stderr, /0 or 1/);
  const invalid = run({ ...release, DEMOLENS_EAS_PROJECT_ID: "invalid-fixture-value" });
  assert.equal(invalid.status, 1);
  assert.match(invalid.stderr, /Invalid DEMOLENS_EAS_PROJECT_ID/);
  assert.doesNotMatch(invalid.stderr, /invalid-fixture-value/);
});
