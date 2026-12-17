import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { MOBILE_PUSH_PATH, prepareNativePush, pushProjectId, pushStatus } from "./mobilePush.ts";

const project = "12345678-1234-1234-1234-123456789abc";

test("native push accepts only an EAS project ID and reads legacy payloads safely", () => {
  assert.equal(pushProjectId(undefined, "invalid", project), project);
  assert.equal(pushProjectId(null, "demolens"), undefined);
  assert.throws(() => pushStatus(null));
  assert.throws(() => pushStatus({ enabled: true }));
  assert.deepEqual(pushStatus({ enabled: false, subscribed: true }), { enabled: false, subscribed: true });
});

function nativePermission() {
  const calls: string[] = [];
  return {
    calls,
    setupChannel: async () => { calls.push("channel"); },
    readPermission: async () => { calls.push("read"); return { granted: false, canAskAgain: true }; },
    askPermission: async () => { calls.push("ask"); return { granted: true, canAskAgain: true }; },
    getToken: async () => { calls.push("token"); return "synthetic-token"; },
    provisionalIos: 3,
    isCurrent: () => true,
  };
}

test("Android sets the channel before permission and reads the token only after permission", async () => {
  const dependencies = nativePermission();
  assert.deepEqual(await prepareNativePush(dependencies), { state: "ready", token: "synthetic-token" });
  assert.deepEqual(dependencies.calls, ["channel", "read", "ask", "token"]);
});

test("a permanently denied permission does not prompt or fetch a token", async () => {
  const dependencies = nativePermission();
  dependencies.readPermission = async () => ({ granted: false, canAskAgain: false });
  assert.deepEqual(await prepareNativePush(dependencies), { state: "denied", canAskAgain: false });
  assert.deepEqual(dependencies.calls, ["channel"]);
});

test("iOS provisional permission can receive push without another prompt", async () => {
  const dependencies = nativePermission();
  assert.deepEqual(await prepareNativePush({
    ...dependencies,
    readPermission: async () => ({ granted: false, canAskAgain: true, ios: { status: 3 } }),
  }), { state: "ready", token: "synthetic-token" });
  assert.deepEqual(dependencies.calls, ["channel", "token"]);
});

test("session changes during a prompt or token fetch discard the registration", async () => {
  for (const phase of ["ask", "token"]) {
    const dependencies = nativePermission();
    let current = true;
    dependencies.isCurrent = () => current;
    if (phase === "ask") dependencies.askPermission = async () => { current = false; return { granted: true, canAskAgain: true }; };
    else dependencies.getToken = async () => { current = false; return "synthetic-token"; };
    assert.deepEqual(await prepareNativePush(dependencies), { state: "cancelled" });
    if (phase === "ask") assert.deepEqual(dependencies.calls, ["channel", "read"]);
  }
});

test("an old push request cannot expire a freshly rotated session", async (t) => {
  const api = new Api("https://demo.example", "old-session");
  let expired = 0;
  api.onExpired = () => { expired++; };
  t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 401 }));
  const request = api.call(MOBILE_PUSH_PATH);
  api.token = "rotated-session";
  await assert.rejects(request, { status: 401 });
  assert.equal(expired, 0);
  await assert.rejects(api.call(MOBILE_PUSH_PATH), { status: 401 });
  assert.equal(expired, 1);
});
