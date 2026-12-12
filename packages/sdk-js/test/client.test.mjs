import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { test } from "node:test";
import { DemoLens, DemoLensError, verifyWebhook } from "../index.mjs";

const fakeFetch = (log) => async (url, init) => {
  log.push({ url, auth: init.headers.Authorization });
  const good = init.headers.Authorization === "Bearer dl_good";
  return { ok: good, status: good ? 200 : 401, statusText: "x", json: async () => (good ? { results: [{ map: "de_mirage" }], rating: 1.1 } : { detail: "Invalid or revoked API key." }) };
};

test("client sends the key and parses", async () => {
  const log = [];
  const dl = new DemoLens("dl_good", { baseUrl: "https://h/api/v1/", fetchImpl: fakeFetch(log) });
  assert.deepEqual(await dl.matches(5), [{ map: "de_mirage" }]);
  assert.deepEqual(log[0], { url: "https://h/api/v1/dev/matches?limit=5", auth: "Bearer dl_good" });
  assert.equal((await dl.stats()).rating, 1.1);
});

test("errors carry status and detail; bad key format fails early", async () => {
  const dl = new DemoLens("dl_bad", { fetchImpl: fakeFetch([]) });
  await assert.rejects(dl.me(), (e) => e instanceof DemoLensError && e.status === 401 && e.detail === "Invalid or revoked API key.");
  assert.throws(() => new DemoLens("sk-wrong"), TypeError);
});

const header = (secret, t, body) => `t=${t},v1=${createHmac("sha256", secret).update(`${t}.${body}`).digest("hex")}`;

test("verifyWebhook accepts valid and rejects replay, tamper, wrong secret, junk", () => {
  const body = '{"event":"ping"}', h = header("whsec_x", 1000, body);
  assert.equal(verifyWebhook("whsec_x", h, body, { now: 1100 }), true);
  assert.equal(verifyWebhook("whsec_x", h, body, { now: 1301 }), false);
  assert.equal(verifyWebhook("whsec_x", h, body + " ", { now: 1100 }), false);
  assert.equal(verifyWebhook("whsec_y", h, body, { now: 1100 }), false);
  for (const junk of ["", "garbage", "t=abc,v1=00", "t=1000"]) assert.equal(verifyWebhook("whsec_x", junk, body, { now: 1100 }), false);
});

// Cross-language vector produced by the server's accounts.webhooks.sign(): keeps both SDKs and the server in step.
test("accepts a signature made by the Python server code", () => {
  const body = '{"data":{"match_id":7},"event":"match.analyzed","id":"match.analyzed:7"}';
  assert.equal(verifyWebhook("whsec_test", `t=1700000000,v1=3e642680cfb4133924f78c3571f58749b5a7b0cfb47a6ea7ebd409bfdf4f7e97`, body, { now: 1700000000 }), true);
});
