import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { chatCoach, type ChatTransport } from "./chatStream.ts";

const base = "https://demo.example/api/v1";
const reply = { reply: "Oʻyinda mashq qiling 🎯", ungrounded: ["42"], spent_usd: 0.02, budget_usd: 1 };
const start = { type: "start" };
const done = { type: "done", ...reply };
const progress = (characters: number) => ({ type: "progress", characters });
const event = (data: object) => JSON.stringify(data) + "\n";
const encoder = new TextEncoder();
const invalid = { code: "chat_stream_invalid" };
const cancelled = { code: "chat_stream_cancelled" };

function stream(body: ReadableStream<Uint8Array>) {
  return new Response(body, { headers: { "Content-Type": "application/x-ndjson; charset=utf-8" } });
}

function chunks(...values: Uint8Array[]) {
  return stream(new ReadableStream({
    start(controller) {
      for (const bytes of values) controller.enqueue(bytes);
      controller.close();
    },
  }));
}

function coach(transport: ChatTransport, api = new Api(base, "token"), signal = new AbortController().signal, show = (_: number) => {}) {
  return chatCoach(api, "Savol", [], "uz", signal, show, transport);
}

test("mobile chat emits progress before the final answer and decodes split UTF-8", async () => {
  let writer!: ReadableStreamDefaultController<Uint8Array>;
  const body = stream(new ReadableStream({ start(controller) { writer = controller; } }));
  const shown = Promise.withResolvers<number>();
  const result = coach(async () => body, undefined, undefined, shown.resolve);
  writer.enqueue(encoder.encode(event(start) + event(progress(13))));
  assert.equal(await shown.promise, 13);
  for (const byte of encoder.encode(event(done))) writer.enqueue(Uint8Array.of(byte));
  writer.close();
  assert.deepEqual(await result, reply);
  assert.equal(body.body?.locked, false);
});

test("legacy JSON uses the same authenticated POST with no retry", async () => {
  const api = new Api(base, "account-token");
  const { signal } = new AbortController();
  const history = [{ role: "assistant" as const, content: "Avvalgi javob" }];
  let calls = 0;
  assert.deepEqual(await chatCoach(api, "Davomi?", history, "uz", signal, () => assert.fail(), async (url, init) => {
    calls++;
    assert.equal(url, `${base}/ai/chat`);
    assert.deepEqual(init.headers, {
      Authorization: "Token account-token",
      "Content-Type": "application/json",
      Accept: "application/json, application/x-ndjson",
    });
    assert.equal(init.method, "POST");
    assert.equal(init.redirect, "error");
    assert.equal(init.credentials, "omit");
    assert.equal(init.signal, signal);
    assert.deepEqual(JSON.parse(init.body), { message: "Davomi?", history, lang: "uz", stream: true });
    return Response.json(reply);
  }), reply);
  assert.equal(calls, 1);
});

test("incomplete, oversized and malformed streams produce no usable answer", async () => {
  for (const wire of [
    event(start),
    event(start) + JSON.stringify(done),
    event(start) + event(done) + event(done),
    event(start) + event(done) + "unexpected",
    event(start) + event({ type: "delta", text: "unchecked" }) + event(done),
    event(start) + event(progress(3)) + event(progress(2)) + event(done),
    event(start) + event({ ...done, reply: "", spent_usd: -1 }),
    event(done),
    event(start) + "x".repeat(129 * 1024),
    event(start) + "x".repeat(513 * 1024),
  ]) await assert.rejects(coach(async () => chunks(encoder.encode(wire))), invalid);
  await assert.rejects(coach(async () => chunks(encoder.encode(event(start)), Uint8Array.of(0xc3))), invalid);
  await assert.rejects(coach(async () => Response.json({ ...reply, ungrounded: [42] })), invalid);
});

test("terminal errors and HTTP validation preserve user-safe server codes", async () => {
  const refusal = { type: "error", code: "refused", detail: "The AI could not answer." };
  await assert.rejects(coach(async () => chunks(encoder.encode(event(start) + event(refusal)))), {
    code: "refused", message: refusal.detail,
  });
  await assert.rejects(coach(async () => Response.json({ message: ["Try a shorter question."] }, { status: 400 })), {
    status: 400, message: "Try a shorter question.",
  });
});

test("only an active token can be expired by a 401", async () => {
  const api = new Api(base, "prior");
  let expirations = 0;
  api.onExpired = () => { expirations++; };
  const fetchReply = Promise.withResolvers<Response>();
  const pending = coach(async () => fetchReply.promise, api);
  api.token = "rotated";
  fetchReply.resolve(new Response(null, { status: 401 }));
  await assert.rejects(pending, cancelled);
  assert.equal(expirations, 0);

  await assert.rejects(coach(async () => new Response(null, { status: 401 }), api), { status: 401 });
  assert.equal(expirations, 1);
  api.token = null;
  await assert.rejects(coach(async () => assert.fail("Request sent without active token"), api), cancelled);
});

test("abort cancels a waiting stream reader and drops the reply", async () => {
  const operation = new AbortController();
  let closed = false;
  const body = stream(new ReadableStream<Uint8Array>({
    start(controller) { controller.enqueue(encoder.encode(event(start) + event(progress(10)))); },
    cancel() { closed = true; },
  }));
  const shown = Promise.withResolvers<number>();
  const result = coach(async () => body, undefined, operation.signal, shown.resolve);
  assert.equal(await shown.promise, 10);
  operation.abort();
  await assert.rejects(result, cancelled);
  assert.equal(closed, true);
  assert.equal(body.body?.locked, false);
});

test("rotation suppresses stale progress and completion, even in a single chunk", async () => {
  const api = new Api(base, "original");
  const counts: number[] = [];
  const transport = async () => chunks(encoder.encode(event(start) + event(progress(10)) + event(progress(11)) + event(done)));
  await assert.rejects(coach(transport, api, undefined, (count) => {
    counts.push(count);
    api.token = "replacement";
  }), cancelled);
  assert.deepEqual(counts, [10]);
});
