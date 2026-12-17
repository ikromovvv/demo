import assert from "node:assert/strict";
import { test } from "node:test";
import { accountApi, deletionAllowed, retireSecret, webhookUrlAccepted } from "./account/accountApi.ts";
import { accountErrorLabel, accountStrings } from "./account/accountStrings.ts";

function recordingClient() {
  const calls: unknown[][] = [];
  const client = accountApi({
    async call<T>(...args: unknown[]): Promise<T> {
      calls.push(args);
      return null as T;
    },
  });
  return { client, calls };
}

test("authenticator setup and recovery use the existing account API contract", async () => {
  const { client, calls } = recordingClient();
  const signal = new AbortController().signal;
  await client.twoFactor(signal);
  await client.setupTwoFactor();
  await client.enableTwoFactor(" 123456 ");
  await client.disableTwoFactor(" existing password ", " recovery-code ");
  assert.deepEqual(calls, [
    ["/auth/2fa/status", undefined, "GET", signal],
    ["/auth/2fa/setup", {}],
    ["/auth/2fa/enable", { code: "123456" }],
    ["/auth/2fa/disable", { password: " existing password ", code: "recovery-code" }],
  ]);
});

test("API keys and webhooks send explicit scopes, events and mutation methods", async () => {
  const { client, calls } = recordingClient();
  await client.keys();
  await client.createKey(" Mobile stats ", ["stats:read"]);
  await client.revokeKey(3);
  await client.webhooks();
  await client.createWebhook(" https://example.test/hook ", ["match.analyzed"]);
  await client.testWebhook(9);
  await client.enableWebhook(9);
  await client.deleteWebhook(9);
  assert.deepEqual(calls, [
    ["/auth/api-keys", undefined, "GET", undefined],
    ["/auth/api-keys", { name: "Mobile stats", scopes: ["stats:read"] }],
    ["/auth/api-keys/3", undefined, "DELETE"],
    ["/auth/webhooks", undefined, "GET", undefined],
    ["/auth/webhooks", { url: "https://example.test/hook", events: ["match.analyzed"] }],
    ["/auth/webhooks/9/test", undefined, "POST"],
    ["/auth/webhooks/9", undefined, "POST"],
    ["/auth/webhooks/9", undefined, "DELETE"],
  ]);
});

test("account deletion requires an exact username and any configured password", async () => {
  const { client, calls } = recordingClient();
  assert.equal(deletionAllowed("Alice", "alice", "secret", true), false);
  assert.equal(deletionAllowed("Alice", "Alice", "", true), false);
  assert.equal(deletionAllowed("Alice", "Alice", "", false), true);
  assert.equal(deletionAllowed("Alice", " Alice ", " existing password ", true), true);
  await client.deleteAccount(" Alice ", " existing password ");
  assert.deepEqual(calls, [["/auth/me/delete", { username: "Alice", password: " existing password " }]]);
});

test("webhook field accepts HTTPS with no embedded credentials or fragment", () => {
  assert.equal(webhookUrlAccepted(" https://example.test/hook?type=event "), true);
  for (const url of ["http://example.test/hook", "//example.test/hook", "https://user:pass@example.test/hook", "https://example.test/hook#hash"]) {
    assert.equal(webhookUrlAccepted(url), false);
  }
});

test("revoking or deleting the record clears only its one-time secret", () => {
  const secret = { id: 7, value: "synthetic-secret" };
  assert.equal(retireSecret(secret, 8), secret);
  assert.equal(retireSecret(secret, 7), null);
  assert.equal(retireSecret(null, 7), null);
});

test("account deletion errors identify an incorrect password and owned teams in both languages", () => {
  for (const lang of ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"] as const) {
    const words = accountStrings[lang];
    assert.equal(accountErrorLabel(lang, 400, "invalid_password"), words.invalidPassword);
    assert.equal(accountErrorLabel(lang, 400, "team_owner"), words.teamOwner);
    assert.equal(accountErrorLabel(lang, 400, "unknown"), words.failed);
  }
});
