import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, ApiError } from "./api.ts";
import { createDevicePanel, deviceOnline, nextDeviceExpiry, type DeviceSnapshot, type LinkedDevice } from "./devicePanel.ts";

const tick = () => new Promise<void>((resolve) => setImmediate(resolve));
const device: LinkedDevice = { id: 12, name: "Home PC", os: "windows", version: "0.4.0", last_seen: "2026-12-17T00:00:00Z" };

function fixture() {
  const api = new Api("https://demo.example/api/v1", "old-token");
  const calls: { path: string; method?: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: unknown) => void }[] = [];
  api.call = (path, _body, method, signal) =>
    new Promise((resolve, reject) => calls.push({ path, method, signal, resolve, reject }));
  const snapshots: DeviceSnapshot[] = [];
  const panel = createDevicePanel(api, (result) => snapshots.push(result));
  return { api, calls, panel, latest: () => snapshots.at(-1) };
}

test("device presence expires 90 seconds after last contact", () => {
  const seen = Date.parse(device.last_seen!);
  assert.equal(deviceOnline(device, seen + 89_999), true);
  assert.equal(deviceOnline(device, seen + 90_000), false);
  const invalid = { ...device, last_seen: "unknown" };
  assert.equal(deviceOnline(invalid, seen), false);
  assert.equal(nextDeviceExpiry([invalid, device], seen), seen + 90_000);
  assert.equal(nextDeviceExpiry([device], seen + 90_000), null);
});

test("refresh can recover from an offline request and coalesces resume and live hints", async (t) => {
  const { panel, calls, latest } = fixture();
  t.after(panel.close);
  panel.refresh();
  await tick();
  assert.deepEqual([calls[0].path, calls[0].method], ["/auth/devices", "GET"]);
  calls[0].reject(new Error("offline"));
  await tick();
  assert.equal(latest()?.loadFailed, true);
  panel.refresh();
  panel.refresh();
  await tick();
  assert.equal(calls.length, 2);
  calls[1].resolve({ results: [device] });
  await tick();
  assert.deepEqual(latest()?.devices, [device]);
  assert.equal(latest()?.loadFailed, false);
});

test("confirmation after token replacement or screen close cannot send a DELETE", async (t) => {
  const { panel, calls, api } = fixture();
  t.after(panel.close);
  panel.refresh();
  await tick();
  calls[0].resolve({ results: [device] });
  await tick();

  api.token = "replacement-token";
  await panel.revoke(device.id);
  assert.equal(calls.length, 1);
  api.token = "old-token";
  panel.close();
  await panel.revoke(device.id);
  assert.equal(calls.length, 1);
});

test("already disconnected counts as success and an older list cannot resurrect the agent", async (t) => {
  const { panel, calls, latest } = fixture();
  t.after(panel.close);
  panel.refresh();
  await tick();
  calls[0].resolve({ results: [device] });
  await tick();
  panel.refresh();
  await tick();
  const pending = panel.revoke(device.id);
  await panel.revoke(device.id);
  assert.equal(calls.length, 3);
  assert.deepEqual([calls[2].path, calls[2].method], ["/auth/devices/12", "DELETE"]);
  calls[2].reject(new ApiError("Already disconnected", 404));
  await pending;
  assert.deepEqual(latest()?.devices, []);
  assert.equal(latest()?.revokeFailed, false);
  calls[1].resolve({ results: [device] });
  await tick();
  assert.deepEqual(latest()?.devices, []);
  assert.equal(calls.length, 4);
  calls[3].resolve({ results: [] });
  await tick();
});

test("a failed disconnect leaves the agent visible and cleanup aborts pending revocation", async (t) => {
  const { panel, calls, latest } = fixture();
  t.after(panel.close);
  panel.refresh();
  await tick();
  calls[0].resolve({ results: [device] });
  await tick();

  const rejected = panel.revoke(device.id);
  calls[1].reject(new Error("offline"));
  await rejected;
  assert.equal(latest()?.revokeFailed, true);
  assert.deepEqual(latest()?.devices, [device]);

  const removal = panel.revoke(device.id);
  panel.close();
  assert.equal(calls[2].signal?.aborted, true);
  calls[2].resolve(null);
  await removal;
  assert.deepEqual(latest()?.devices, [device]);
});
