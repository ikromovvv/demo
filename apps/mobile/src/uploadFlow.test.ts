import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { hasDemoHeader, uploadDemoForSession, type UploadStatus } from "./uploadFlow.ts";

const base = "https://demo.example.com";
const success = { status: 200, body: JSON.stringify({ id: 7, status: "analyzed", match_id: 3 }) };
const denied = { status: 401, body: "" };

test("CS2 validation reads eight bytes and closes the handle for valid and invalid files", async () => {
  const magic = new TextEncoder().encode("PBDEMS2\0");
  const headers = [magic, magic.slice(0, -1), new TextEncoder().encode("HL2DEMO\0"), new Uint8Array()];
  for (const bytes of headers) {
    let closed = 0;
    assert.equal(await hasDemoHeader(() => ({
      async readBytes(length) {
        assert.equal(length, 8);
        return bytes;
      },
      close: () => { closed++; },
    })), bytes === magic);
    assert.equal(closed, 1);
  }

  let closed = false;
  await assert.rejects(hasDemoHeader(() => ({
    async readBytes() { throw new Error("File unreadable"); },
    close: () => { closed = true; },
  })), /File unreadable/);
  assert.equal(closed, true);
});

test("mid-transfer cancellation forwards the signal and suppresses late progress and errors", async () => {
  const api = new Api(base, "token");
  const controller = new AbortController();
  const states: UploadStatus[] = [];
  let lateProgress!: (value: { bytesSent: number; totalBytes: number }) => void;
  let cancelled = false;
  const pending = uploadDemoForSession(api, "token", controller.signal, (_, signal, progress) => {
    assert.equal(signal, controller.signal);
    lateProgress = progress;
    progress({ bytesSent: 1, totalBytes: -1 });
    progress({ bytesSent: 505, totalBytes: 1000 });
    progress({ bytesSent: 509, totalBytes: 1000 });
    progress({ bytesSent: 100, totalBytes: 1000 });
    return new Promise((_, reject) => signal.addEventListener("abort", () => {
      cancelled = true;
      reject(new Error("Aborted"));
    }, { once: true }));
  }, (status) => states.push(status));
  controller.abort();
  lateProgress({ bytesSent: 1000, totalBytes: 1000 });
  assert.equal(await pending, false);
  assert.equal(cancelled, true);
  assert.deepEqual(states, [{ key: "uploading" }, { key: "uploading", percent: 50 }]);
});

test("native upload expires only the session that sent the request", async () => {
  const api = new Api(base, "old-token");
  let expired = 0;
  api.onExpired = () => { expired++; };
  const { signal } = new AbortController();
  let reply!: (response: typeof denied) => void;
  let progress!: (value: { bytesSent: number; totalBytes: number }) => void;
  const states: UploadStatus[] = [];
  const upload = uploadDemoForSession(api, "old-token", signal, (authorization, _, onProgress) => {
    assert.equal(authorization, "Token old-token");
    progress = onProgress;
    return new Promise((resolve) => { reply = resolve; });
  }, (status) => states.push(status));

  api.token = "new-token";
  progress({ bytesSent: 3, totalBytes: 4 });
  reply(denied);
  assert.equal(await upload, false);
  assert.equal(expired, 0);
  assert.deepEqual(states, [{ key: "uploading" }]);
  assert.equal(await uploadDemoForSession(api, "new-token", signal, async () => denied, () => {}), false);
  assert.equal(expired, 1);
});

test("signed-out and cancelled uploads cannot publish stale completion", async () => {
  const api = new Api(base, "token");
  const controller = new AbortController();
  const states: UploadStatus[] = [];
  let reply!: (response: typeof success) => void;
  const upload = uploadDemoForSession(api, "token", controller.signal, () =>
    new Promise((resolve) => { reply = resolve; }), (state) => states.push(state));
  controller.abort();
  reply(success);
  assert.equal(await upload, false);
  assert.deepEqual(states, [{ key: "uploading" }]);

  api.token = null;
  assert.equal(await uploadDemoForSession(api, "token", new AbortController().signal, async () => {
    assert.fail("an upload must not start after sign-out");
  }, () => {}), false);

  api.token = "new-token";
  assert.equal(await uploadDemoForSession(api, "new-token", new AbortController().signal, async () => success, (state) => states.push(state)), true);
  assert.equal(states.at(-1)?.key, "uploaded");
});

test("unmount cancels an active poll and prevents a late 401 from expiring credentials", async (t) => {
  const api = new Api(base, "token");
  const controller = new AbortController();
  let expires = 0;
  let accepted = 0;
  api.onExpired = () => { expires++; };
  const states: UploadStatus[] = [];
  let reply!: (response: Response) => void;
  const request = new Promise<RequestInit | undefined>((resolve) => {
    t.mock.method(globalThis, "fetch", (_url, options) => {
      resolve(options);
      return new Promise<Response>((done) => { reply = done; });
    });
  });
  const upload = uploadDemoForSession(api, "token", controller.signal, async () => ({
    status: 200, body: JSON.stringify({ id: 7, status: "parsing" }),
  }), (state) => states.push(state), () => { accepted++; });

  const options = await request;
  assert.equal(accepted, 1);
  controller.abort();
  assert.equal(options?.signal?.aborted, true);
  reply(new Response(null, { status: 401 }));
  assert.equal(await upload, false);
  await new Promise<void>((resolve) => setImmediate(resolve));
  assert.equal(expires, 0);
  assert.deepEqual(states, [{ key: "uploading" }, { key: "parsing" }]);
});
