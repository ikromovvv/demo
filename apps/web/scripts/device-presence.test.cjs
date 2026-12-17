const assert = require("node:assert/strict");
const { test } = require("node:test");
const { deviceOnline, devicePollDelay, deviceReads, nextDeviceExpiry } = require("../lib/devicePresence.ts");

test("presence expires at 90 seconds without another network response", () => {
  const first = { last_seen: "2026-01-01T00:00:00Z" };
  const second = { last_seen: "2026-01-01T00:00:30Z" };
  const noHeartbeat = { last_seen: null };
  const invalid = { last_seen: "unknown" };
  const devices = [first, second, noHeartbeat, invalid];
  const now = Date.parse(first.last_seen);
  assert.equal(nextDeviceExpiry(devices, now), now + 90_000);
  assert.equal(deviceOnline(first.last_seen, now + 89_999), true);
  assert.equal(deviceOnline(first.last_seen, now + 90_000), false);
  assert.equal(nextDeviceExpiry(devices, now + 90_000), now + 120_000);
  assert.equal(nextDeviceExpiry(devices, now + 120_000), null);
  assert.equal(deviceOnline(noHeartbeat.last_seen, now), false);
  assert.equal(deviceOnline(invalid.last_seen, now), false);
});

test("a list response started before a successful removal cannot reinsert a device", () => {
  const scope = deviceReads("session", () => "session");
  const stale = scope.capture();
  scope.invalidate();
  const fresh = scope.capture();
  assert.equal(stale(), false);
  assert.equal(fresh(), true);
  assert.equal(scope.current(), true);
});

test("in-flight responses are ignored after a session change or unmount", () => {
  let token = "session-a";
  const scope = deviceReads(token, () => token);
  const read = scope.capture();
  token = "session-b";
  assert.equal(read(), false);
  assert.equal(scope.current(), false);

  const replacement = deviceReads(token, () => token);
  const latest = replacement.capture();
  replacement.close();
  assert.equal(latest(), false);
  assert.equal(replacement.current(), false);
});

test("live reads leave time to observe the next quiet device heartbeat before expiry", () => {
  const last_seen = "2026-01-01T00:00:00Z";
  const lastHeartbeat = Date.parse(last_seen);
  const devices = [{ last_seen }];
  // The read comes just before the next 60-second heartbeat, with no hint.
  const readAt = lastHeartbeat + 59_999;
  const nextReadAt = readAt + devicePollDelay(devices, readAt, true);
  assert.ok(nextReadAt > lastHeartbeat + 60_000);
  assert.equal(deviceOnline(last_seen, nextReadAt), true);
  assert.equal(devicePollDelay(devices, lastHeartbeat + 90_000, true), 60_000);
  assert.equal(devicePollDelay(devices, readAt, false), 20_000);
});
