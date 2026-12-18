import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import {
  connectedAppDate, connectedScopeLabel, createConnectedApps, type ConnectedAppsSnapshot,
} from "./account/connectedAppsState.ts";

const tick = () => new Promise<void>((resolve) => setImmediate(resolve));
const app = {
  app_id: 7, name: "Replay Viewer", developer: "Demo creator", scopes: ["matches:read"],
  since: "2026-12-17T00:00:00Z", last_used_at: null,
};
const second = { ...app, app_id: 9, name: "Stats viewer" };
const path = "/api/v1/auth/connected-apps";

test("permission labels preserve unknown scopes and invalid dates have no timestamp", () => {
  assert.equal(connectedScopeLabel("matches:read", (key) => key), "appsScopeMatches");
  assert.equal(connectedScopeLabel("review:read", (key) => key), "review:read");
  assert.equal(connectedScopeLabel("constructor", (key) => key), "constructor");
  assert.equal(connectedAppDate(app.since)?.toISOString(), "2026-12-17T00:00:00.000Z");
  for (const date of [null, undefined, "", "invalid"]) assert.equal(connectedAppDate(date), null);
});

function fixture(t: Parameters<Parameters<typeof test>[1]>[0]) {
  const api = new Api("https://demo.example", "old");
  const snapshots: ConnectedAppsSnapshot[] = [];
  const calls: { path: string; init?: RequestInit; respond: (res: Response) => void }[] = [];
  t.mock.method(globalThis, "fetch", (url: string, init?: RequestInit) =>
    new Promise<Response>((respond) => calls.push({ path: new URL(url).pathname, init, respond })));
  const panel = createConnectedApps(api, (snapshot) => snapshots.push(snapshot));
  t.after(panel.close);
  return { panel, api, calls, latest: () => snapshots.at(-1) };
}

test("only the connected apps list enters its error state and manual refresh recovers", async (t) => {
  const { panel, calls, latest } = fixture(t);
  panel.refresh();
  await tick();
  assert.equal(calls[0].path, path);
  calls[0].respond(Response.json({}, { status: 503 }));
  await tick();
  assert.equal(latest()?.loadFailed, true);
  panel.refresh();
  assert.equal(latest()?.loadFailed, false);
  await tick();
  calls[1].respond(Response.json({ results: [app] }));
  await tick();
  assert.deepEqual(latest()?.apps, [app]);
});

for (const status of [204, 404]) {
  test(`disconnect ${status} removes only the selected app and ignores an older list`, async (t) => {
    const { panel, calls, latest } = fixture(t);
    panel.refresh();
    await tick();
    calls[0].respond(Response.json({ results: [app, second] }));
    await tick();

    panel.refresh();
    await tick();
    const sent = panel.revoke(app.app_id);
    await panel.revoke(app.app_id);
    await panel.revoke(second.app_id);
    assert.equal(calls.length, 3);
    assert.equal(calls[2].path, `${path}/${app.app_id}`);
    assert.equal(calls[2].init?.method, "DELETE");
    calls[2].respond(new Response(null, { status }));
    await sent;
    assert.deepEqual(latest()?.apps, [second]);

    calls[1].respond(Response.json({ results: [app, second] }));
    await tick();
    assert.deepEqual(latest()?.apps, [second]);
    assert.equal(calls[3].init?.method, "GET");
    calls[3].respond(Response.json({ results: [second] }));
  });
}

test("a failed disconnect keeps the row and allows another confirmed request", async (t) => {
  const { panel, calls, latest } = fixture(t);
  panel.refresh();
  await tick();
  calls[0].respond(Response.json({ results: [app] }));
  await tick();
  const sent = panel.revoke(app.app_id);
  calls[1].respond(Response.json({}, { status: 503 }));
  await sent;
  assert.equal(latest()?.revokeFailed, true);
  assert.equal(latest()?.pending, null);
  assert.deepEqual(latest()?.apps, [app]);
  const retried = panel.revoke(app.app_id);
  assert.equal(latest()?.revokeFailed, false);
  calls[2].respond(new Response(null, { status: 204 }));
  await retried;
});

test("account change blocks old controls, and closing aborts a late 401 on read and delete", async (t) => {
  const { panel, api, calls, latest } = fixture(t);
  let expired = 0;
  api.onExpired = () => { expired++; };
  panel.refresh();
  await tick();
  calls[0].respond(Response.json({ results: [app] }));
  await tick();
  panel.refresh();
  await tick();
  const sent = panel.revoke(app.app_id);
  api.token = "new";
  await panel.revoke(app.app_id);
  panel.refresh();
  panel.close();
  assert.equal(calls.length, 3);
  assert.equal(calls[1].init?.signal?.aborted, true);
  assert.equal(calls[2].init?.signal?.aborted, true);
  api.token = "old";
  calls[1].respond(Response.json({}, { status: 401 }));
  calls[2].respond(Response.json({}, { status: 401 }));
  await sent;
  await tick();
  assert.equal(expired, 0);
  assert.equal(latest()?.pending, app.app_id);
});
