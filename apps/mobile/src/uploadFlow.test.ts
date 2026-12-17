import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { uploadDemoForSession, type UploadStatus } from "./uploadFlow.ts";

const base = "https://demo.example.com";
const success = { status: 200, body: JSON.stringify({ id: 7, status: "analyzed", match_id: 3 }) };
const denied = { status: 401, body: "" };

test("native upload expires only the session that sent the request", async () => {
  const api = new Api(base, "old-token");
  let expired = 0;
  api.onExpired = () => { expired++; };
  const { signal } = new AbortController();
  let reply!: (response: typeof denied) => void;
  const upload = uploadDemoForSession(api, "old-token", signal, (authorization) => {
    assert.equal(authorization, "Token old-token");
    return new Promise((resolve) => { reply = resolve; });
  }, () => {});

  api.token = "new-token";
  reply(denied);
  assert.equal(await upload, false);
  assert.equal(expired, 0);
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
  }), (state) => states.push(state));

  const options = await request;
  controller.abort();
  assert.equal(options?.signal?.aborted, true);
  reply(new Response(null, { status: 401 }));
  assert.equal(await upload, false);
  await new Promise<void>((resolve) => setImmediate(resolve));
  assert.equal(expires, 0);
  assert.deepEqual(states, [{ key: "uploading" }, { key: "parsing" }]);
});
