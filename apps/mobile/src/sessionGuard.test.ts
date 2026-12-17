import assert from "node:assert/strict";
import { test } from "node:test";
import { createSessionGuard, isSessionToken } from "./sessionGuard.ts";

test("session tokens must be nonempty and safe to put in an HTTP header", () => {
  for (const token of [undefined, null, {}, [], 1, "", " ", " token", "token ", "token\t", "token\n", "token\r", "sëssion"]) {
    assert.equal(isSessionToken(token), false);
  }
  assert.equal(isSessionToken("ab01_-"), true);
});

test("late profile and error responses from a retired client are ignored", async () => {
  const first = { token: "session-a" };
  const second = { token: "session-b" };
  const guard = createSessionGuard<typeof first>();
  guard.replace(first);
  const token = first.token;
  const updates: string[] = [];
  const profile = Promise.withResolvers<string>();
  const failure = Promise.withResolvers<void>();
  const pending = [
    profile.promise.then((name) => { if (guard.isCurrent(first, token)) updates.push(name); }),
    failure.promise.catch(() => { if (guard.isCurrent(first, token)) updates.push("offline"); }),
  ];

  guard.replace(second);
  profile.resolve("old profile");
  failure.reject(new Error("server unreachable"));
  await Promise.all(pending);

  assert.deepEqual(updates, []);
  assert.equal(first.token, null);
  assert.equal(guard.isCurrent(second, second.token), true);
});

test("rotation rejects late expiry and token updates for the superseded credential", async () => {
  const client = { token: "original" };
  const guard = createSessionGuard<typeof client>();
  guard.replace(client);
  const original = client.token;
  const expiry = Promise.withResolvers<void>();
  const rotation = Promise.withResolvers<string>();
  const pending = [
    expiry.promise.then(() => { if (guard.isCurrent(client, original)) guard.replace(null); }),
    rotation.promise.then((token) => { if (guard.isCurrent(client, original)) client.token = token; }),
  ];

  client.token = "rotated";
  expiry.resolve();
  rotation.resolve("late rotation");
  await Promise.all(pending);

  assert.equal(guard.isCurrent(client, "rotated"), true);
});

test("logout invalidates callbacks even when the next client has the same credential", async () => {
  const first = { token: "same" };
  const guard = createSessionGuard<typeof first>();
  guard.replace(first);
  const token = first.token;
  const logout = Promise.withResolvers<void>();
  const pending = logout.promise.then(() => {
    if (guard.isCurrent(first, token)) guard.replace(null);
  });

  guard.replace(null);
  assert.equal(guard.hasSession(), false);
  assert.equal(guard.isCurrent(first, null), false);
  const second = { token };
  guard.replace(second);
  logout.resolve();
  await pending;

  assert.equal(guard.isCurrent(second, token), true);
});
