const assert = require("node:assert/strict");
const { test } = require("node:test");
const { readChatReply } = require("../lib/chatStream.ts");
const { API_URL, chatCoach } = require("../lib/api.ts");

const textEncoder = new TextEncoder();
const done = { type: "done", reply: "Oʻyinda mashq qiling 🎯", ungrounded: ["42"], spent_usd: 0.02, budget_usd: 1 };
const { type, ...reply } = done;
const start = { type: "start" };
const event = (data) => JSON.stringify(data) + "\n";
const invalid = { code: "chat_stream_invalid" };

function streamResponse(chunks) {
  return new Response(new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      controller.close();
    },
  }), { headers: { "Content-Type": "application/x-ndjson; charset=utf-8" } });
}

test("progress carries counts and split UTF-8 preserves the grounded terminal reply", async () => {
  const bytes = textEncoder.encode(event(start) + event({ type: "progress", characters: 12 }) + event(done));
  const chunks = [...bytes].map((byte) => Uint8Array.of(byte));
  const progress = [];
  assert.deepEqual(await readChatReply(streamResponse(chunks), (count) => progress.push(count)), reply);
  assert.deepEqual(progress, [12]);
});

test("invalid and interrupted streams cannot publish an answer", async () => {
  const badStreams = [
    event(start) + event({ type: "progress", characters: 1 }),
    event(start) + JSON.stringify(done),
    event(start) + event(done) + event(done),
    event(start) + event({ type: "progress", characters: -1 }) + event(done),
    event(start) + event({ type: "delta", text: "unreviewed" }) + event(done),
    event(done),
    event(start) + "x".repeat(129 * 1024),
    event(start) + "x".repeat(513 * 1024),
  ];
  for (const data of badStreams) {
    await assert.rejects(readChatReply(streamResponse([textEncoder.encode(data)]), () => {}), invalid);
  }
  await assert.rejects(readChatReply(streamResponse([Uint8Array.of(0xff)]), () => {}), invalid);
});

test("the terminal failure keeps the server reason and never publishes a reply", async () => {
  const data = event(start) + event({ type: "error", code: "ai_unsafe", detail: "The answer was discarded." });
  await assert.rejects(readChatReply(streamResponse([textEncoder.encode(data)]), () => {}), {
    code: "ai_unsafe", message: "The answer was discarded.",
  });
});

test("one POST supports a legacy JSON response with the current session and signal", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json(reply));
  const previousWindow = globalThis.window;
  globalThis.window = { localStorage: { getItem: () => "test-token" } };
  t.after(() => {
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  });
  const { signal } = new AbortController();
  const progress = t.mock.fn();
  assert.deepEqual(await chatCoach("Question", [], "uz", signal, progress), reply);
  const fetch = globalThis.fetch;
  assert.equal(fetch.mock.callCount(), 1);
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.equal(url, `${API_URL}/ai/chat`);
  assert.equal(options.method, "POST");
  assert.equal(options.signal, signal);
  assert.equal(options.headers.Authorization, "Token test-token");
  assert.equal(options.redirect, "error");
  assert.deepEqual(JSON.parse(options.body), { message: "Question", history: [], lang: "uz", stream: true });
  assert.equal(progress.mock.callCount(), 0);
});

test("aborts and preflight errors never retry a billable request", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async (_url, { signal }) => {
    signal.throwIfAborted();
    return Response.json({ detail: "Allowance reached", code: "budget" }, { status: 429 });
  });
  const controller = new AbortController();
  await assert.rejects(chatCoach("Question", [], "en", controller.signal, () => {}), { code: "budget", status: 429 });
  controller.abort();
  await assert.rejects(chatCoach("Question", [], "en", controller.signal, () => {}), { name: "AbortError" });
  assert.equal(fetch.mock.callCount(), 2);
});

test("stopping an active stream discards the unfinished turn", async (t) => {
  const controller = new AbortController();
  const fetch = t.mock.method(globalThis, "fetch", async (_url, { signal }) => new Response(new ReadableStream({
    start(stream) {
      stream.enqueue(textEncoder.encode(event(start) + event({ type: "progress", characters: 12 })));
      signal.addEventListener("abort", () => stream.error(signal.reason), { once: true });
    },
  }), { headers: { "Content-Type": "application/x-ndjson" } }));
  const progress = [];
  const operation = chatCoach("Question", [], "en", controller.signal, (count) => {
    progress.push(count);
    controller.abort();
  });
  await assert.rejects(operation, { name: "AbortError" });
  assert.deepEqual(progress, [12]);
  assert.equal(fetch.mock.callCount(), 1);
});
