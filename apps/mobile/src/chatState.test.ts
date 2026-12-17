import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, ApiError } from "./api.ts";
import { chatErrorKey, createChatRequests } from "./chatState.ts";

test("stop aborts the request and its late callbacks cannot settle a replacement", async () => {
  const api = new Api("https://demo.example", "session");
  const requests = createChatRequests();
  const first = requests.start(api, "session")!;
  const late = Promise.withResolvers<string>();
  const updates: string[] = [];
  const response = late.promise.then((answer) => {
    if (requests.isCurrent(first)) updates.push(answer);
    return requests.finish(first);
  });

  assert.equal(requests.start(api, "session"), null);
  requests.cancel(first);
  assert.equal(first.controller.signal.aborted, true);
  const replacement = requests.start(api, "session")!;
  late.resolve("superseded reply");

  assert.equal(await response, false);
  assert.deepEqual(updates, []);
  assert.equal(requests.isCurrent(replacement), true);
  assert.equal(requests.finish(replacement), true);
});

test("token rotation prevents stale progress, failures and final replies", () => {
  const api = new Api("https://demo.example", "old-token");
  const requests = createChatRequests();
  const first = requests.start(api, "old-token")!;
  assert.equal(requests.isCurrent(first), true);

  api.token = "new-token";
  assert.equal(requests.isCurrent(first), false);
  requests.cancel(first);
  assert.equal(requests.start(api, "old-token"), null);

  const second = requests.start(api, "new-token")!;
  assert.equal(requests.isCurrent(second), true);
  api.token = null;
  assert.equal(requests.isCurrent(second), false);
  requests.cancel(second);
  assert.equal(second.controller.signal.aborted, true);
});

test("unmount cancels the active request before its first progress callback", () => {
  const api = new Api("https://demo.example", "session");
  const requests = createChatRequests();
  const next = requests.start(api, "session")!;
  requests.cancelActive();
  assert.equal(next.controller.signal.aborted, true);
  assert.equal(requests.isCurrent(next), false);
  assert.equal(requests.finish(next), false);
});

test("chat gives separate guidance for rate limits, validation and interrupted replies", () => {
  assert.equal(chatErrorKey(new ApiError("throttled", 429)), "chatRateLimited");
  assert.equal(chatErrorKey(new ApiError("invalid question", 400)), "chatInvalidQuestion");
  assert.equal(chatErrorKey(new ApiError("invalid reply", 400, "ai_unsafe")), "chatUnsafe");
  assert.equal(chatErrorKey(new ApiError("busy", 200, "busy")), "chatBusy");
  assert.equal(chatErrorKey(new ApiError("truncated", 0, "chat_stream_invalid")), "chatInterrupted");
  assert.equal(chatErrorKey(new TypeError("connection ended")), "chatInterrupted");
});
