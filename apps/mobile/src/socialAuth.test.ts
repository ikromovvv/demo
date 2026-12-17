import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import {
  availableProviders, encodeSocialRandom, exchangeSocialCode, loadSocialProviders,
  openSocialSignIn, parseSocialCallback, socialBase, SOCIAL_CALLBACK,
} from "./socialAuth.ts";

const base = "https://demo.example/api/v1";
const code = "c".repeat(43);
const ticket = "t".repeat(43);
const stateBytes = Uint8Array.from({ length: 32 }, (_, i) => i + 64);
const verifierBytes = new Uint8Array(32).fill(255);
const state = Buffer.from(stateBytes).toString("base64url");
const verifier = Buffer.from(verifierBytes).toString("base64url");
const callback = `${SOCIAL_CALLBACK}?state=${state}&code=${code}`;
const response = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status });

test("social sign-in uses the canonical HTTPS API and known providers only", async (t) => {
  assert.equal(socialBase(" https://DEMO.example/ "), base);
  for (const invalid of ["http://localhost:8000", "file:///tmp/api/v1", "https://demo.example/other", "https://user@demo.example", "https://demo.example/?x=1"]) {
    assert.equal(socialBase(invalid), null);
  }
  assert.deepEqual(availableProviders(null), []);
  const fetch = t.mock.method(globalThis, "fetch", async () => response({ providers: ["discord", "google", "faceit", "steam", "steam", "constructor", {}] }));
  const { signal } = new AbortController();
  assert.deepEqual(await loadSocialProviders(base, signal), ["steam", "faceit", "google", "discord"]);
  assert.equal(fetch.mock.calls[0].arguments[0], `${base}/auth/mobile/providers`);
  assert.equal(fetch.mock.calls[0].arguments[1]?.signal, signal);
});

test("mobile callback accepts only the fixed URL, the initiating state and a single code", () => {
  assert.equal(parseSocialCallback(callback, state), code);
  assert.equal(parseSocialCallback(`${SOCIAL_CALLBACK}?code=${code}&state=${state}`, state), code);
  for (const invalid of [
    callback.replace("uz.demolens.app", "demolens"),
    callback.replace("://auth", "://me@auth"),
    callback.replace("://auth", "://auth:42"),
    callback.replace("/callback?", "/callback/../callback?"),
    callback + "&other=x",
    callback + "#",
    callback + "\n",
    callback + `&code=${code}`,
    `${SOCIAL_CALLBACK}?state=${state}&state=${state}`,
    callback.replace(code, "x"),
    callback.replace(state, "x".repeat(43)),
    callback.replace(`code=${code}`, "error=failed"),
  ]) assert.equal(parseSocialCallback(invalid, state), null, invalid);
});

test("browser launch sends only provider, independent state and the S256 challenge", async (t) => {
  assert.equal(encodeSocialRandom(verifierBytes), verifier);
  assert.equal(encodeSocialRandom(stateBytes), state);
  const fetch = t.mock.method(globalThis, "fetch", async () => response({ ticket }));
  const randoms = [stateBytes, verifierBytes];
  const handoff = await openSocialSignIn(base, "steam", {
    random: async () => randoms.shift()!,
    digest: async (value) => {
      assert.equal(value, verifier);
      return createHash("sha256").update(value).digest("base64");
    },
    browser: async (launch, redirect) => {
      assert.equal(launch, `${base}/auth/mobile/launch?ticket=${ticket}`);
      assert.equal(redirect, SOCIAL_CALLBACK);
      return callback;
    },
  }, new AbortController().signal);
  assert.deepEqual(handoff, { base, code, verifier });
  assert.deepEqual(JSON.parse(String(fetch.mock.calls[0].arguments[1]?.body)), {
    provider: "steam", state, challenge: createHash("sha256").update(verifier).digest("base64url"),
  });
});

test("cancellation discards late tickets and late callbacks", async (t) => {
  const operation = new AbortController();
  const fetch = t.mock.method(globalThis, "fetch", async () => {
    operation.abort();
    return response({ ticket });
  });
  const flow = {
    random: async () => stateBytes,
    digest: async () => createHash("sha256").update(verifier).digest("base64"),
    browser: async () => { throw new Error("Cancelled ticket must never open a browser"); },
  };
  assert.equal(await openSocialSignIn(base, "steam", flow, operation.signal), null);
  fetch.mock.mockImplementation(async () => response({ ticket }));
  const inBrowser = new AbortController();
  assert.equal(await openSocialSignIn(base, "faceit", {
    ...flow,
    browser: async () => { inBrowser.abort(); return callback; },
  }, inBrowser.signal), null);
  assert.equal(await openSocialSignIn(base, "discord", { ...flow, browser: async () => null }, new AbortController().signal), null);
});

test("OTP retries use the original server and verifier, with recovery codes supported", async (t) => {
  const replies = [
    response({ code: "otp_required" }, 400),
    response({ code: "otp_invalid" }, 400),
    response({ token: "session" }),
  ];
  const fetch = t.mock.method(globalThis, "fetch", async () => replies.shift()!);
  const attempt = { base, code, verifier };
  const { signal } = new AbortController();
  assert.deepEqual(await exchangeSocialCode(attempt, "", signal), { otp: "otp_required" });
  assert.deepEqual(await exchangeSocialCode(attempt, "123456", signal), { otp: "otp_invalid" });
  assert.deepEqual(await exchangeSocialCode(attempt, "ab12-cd34", signal), { token: "session" });
  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, request] }) => [url, JSON.parse(String(request?.body))]), [
    [`${base}/auth/exchange`, { code, verifier }],
    [`${base}/auth/exchange`, { code, verifier, otp: "123456" }],
    [`${base}/auth/exchange`, { code, verifier, otp: "ab12-cd34" }],
  ]);
});
