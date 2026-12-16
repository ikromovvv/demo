import { test } from "node:test";
import assert from "node:assert/strict";
import { Api } from "./api.ts";
import { history, importMatch, telegramStatus, telegramURL, telegramUnlink } from "./integrations.ts";

test("FACEIT imports use one authenticated request per action and reject path segments", async t => {
  const api = new Api("https://demo.example", "fixture");
  const calls: string[] = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(init.headers.Authorization, "Token fixture");
    calls.push(init.method + " " + url);
    return Response.json(init.method === "GET" ? { linked: true, results: [] } : { state: "importing" });
  });
  assert.equal((await history(api)).linked, true);
  assert.equal((await importMatch(api, "1-abc")).state, "importing");
  for (const id of ["", "..", "x/y", "id?token", "bad%2f"]) await assert.rejects(importMatch(api, id));
  assert.deepEqual(calls, ["GET https://demo.example/api/v1/faceit/matches", "POST https://demo.example/api/v1/faceit/matches/1-abc/import"]);
});

test("Telegram opens only the configured bot with its one-time code", async t => {
  const api = new Api("https://demo.example", "fixture");
  const good = "https://t.me/example_bot?start=abc-123_X";
  let link = good;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    if (url.endsWith("/status")) return Response.json({ bot: "example_bot", linked: false, enabled: true });
    assert.equal(init.method, "POST");
    if (url.endsWith("/unlink")) return Response.json({ linked: false });
    assert.ok(url.endsWith("/auth/telegram/link"));
    return Response.json({ url: link });
  });
  const { bot } = await telegramStatus(api);
  assert.equal(await telegramURL(api, bot), good);
  for (const bad of [good.replace("https:", "http:"), good + "&next=oops", good.replace("example_bot", "other"), good.replace("t.me", "t.me.example.com")]) {
    link = bad;
    await assert.rejects(telegramURL(api, bot));
  }
  await telegramUnlink(api);
});
