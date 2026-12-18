const assert = require("node:assert/strict");
const { test } = require("node:test");
const { createSessionControls, sessionCountry } = require("../lib/session-management.ts");

const rows = [{ id: 3, current: true }, { id: 8, current: false }, { id: 0, current: false, legacy: true }];

test("revocation sends scoped requests, preserves this device, and refreshes the account list", async (t) => {
  const sent = [];
  let devices = rows;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(init.headers.Authorization, "Token fixture");
    sent.push([init.method ?? "GET", new URL(url, "https://example.test").pathname]);
    if (init.method === "DELETE") {
      devices = devices.filter((row) => row.id !== 8);
      return new Response(null, { status: 204 });
    }
    if (init.method === "POST") {
      devices = devices.filter((row) => row.current);
      return Response.json({ ended: 1 });
    }
    assert.equal(init.cache, "no-store");
    return Response.json({ results: devices });
  });
  let state;
  const controls = createSessionControls("fixture", () => "fixture", (x) => { state = x; }, () => assert.fail());
  await controls.refresh();
  await controls.revoke(3);
  await controls.revoke(999);
  await controls.revoke(8);
  assert.equal(state.ended, 1);
  assert.deepEqual(state.rows.map((row) => row.id), [3, 0]);
  await controls.revoke("others");
  assert.deepEqual(state.rows, [rows[0]]);
  assert.deepEqual(sent.map(([method, path]) => [method, path.replace(/^\/api\/v1/, "")]), [
    ["GET", "/auth/sessions"], ["DELETE", "/auth/sessions/8"], ["GET", "/auth/sessions"],
    ["POST", "/auth/sessions/revoke-others"], ["GET", "/auth/sessions"],
  ]);
});

test("a network failure keeps the current sign-in and an old reply cannot clear a newer account", async () => {
  let token = "first";
  let state;
  let calls = 0;
  const transport = {
    logout: async () => { throw new Error("offline"); },
  };
  const controls = createSessionControls("first", () => token, (x) => { state = x; }, () => { calls++; }, transport);
  await controls.revoke("current");
  assert.equal(state.error, "change");
  assert.equal(calls, 0);

  let reply;
  transport.logout = () => new Promise((resolve) => { reply = resolve; });
  const pending = controls.revoke("current");
  await controls.revoke("current");
  token = "second";
  reply();
  await pending;
  assert.equal(calls, 0);

  transport.logout = async () => { throw Object.assign(new Error("expired"), { status: 401 }); };
  const second = createSessionControls("second", () => token, () => {}, () => { calls++; }, transport);
  await second.revoke("current");
  assert.equal(calls, 1);
});

test("another credential cannot receive a late session list or a mutation response", async () => {
  let selected = "first";
  let reply;
  const events = [];
  const transport = { list: () => new Promise((resolve) => { reply = resolve; }) };
  const controls = createSessionControls("first", () => selected, (state) => events.push(state), () => assert.fail(), transport);
  const pending = controls.refresh();
  selected = "second";
  reply({ results: rows });
  await pending;
  assert.equal(events.length, 1);
  assert.equal(events[0].rows, null);
});

test("session country labels use reported codes and keep unknown values absent", () => {
  assert.equal(sessionCountry("UZ", "en"), "Uzbekistan");
  for (const code of [null, undefined, "XX", "ZZ", "EN,US", "uz"]) assert.equal(sessionCountry(code, "en"), null);
});
