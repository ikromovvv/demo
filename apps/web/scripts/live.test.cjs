const assert = require("node:assert/strict");
const { test } = require("node:test");
const { createLiveConnection, createLiveRefresh, liveSocketUrl } = require("../lib/live.ts");

const ticket = "a".repeat(43);
const settle = async () => { for (let i = 0; i < 5; i++) await Promise.resolve(); };
function setup(t, reply = async () => ({ enabled: true, ticket })) {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  let hidden = false;
  let token = "initial";
  const tickets = [];
  const sockets = [];
  const live = createLiveConnection({
    token: () => token,
    visible: () => !hidden,
    ticket: (signal) => {
      tickets.push(signal);
      return reply(signal);
    },
    random: () => 0,
    connect: () => {
      const socket = { sent: [], send(value) { this.sent.push(value); }, close() { this.closed = true; } };
      sockets.push(socket);
      return socket;
    },
  });
  return { live, tickets, sockets, hide(value) { hidden = value; live.sync(); }, session(value) { token = value; live.sync(); } };
}

function frame(socket, type) {
  socket.onmessage?.({ data: JSON.stringify({ type }) });
}

test("socket uses the API origin and never copies query strings or credentials", () => {
  assert.equal(liveSocketUrl("/api/v1", "https://demo.example/matches?x=a"), "wss://demo.example/api/v1/live/ws");
  assert.equal(liveSocketUrl("https://api.demo.example/api/v1?debug=1", "https://demo.example"), "wss://api.demo.example/api/v1/live/ws");
  assert.equal(liveSocketUrl("/api/v1", "http://localhost:3000"), "ws://localhost:3000/api/v1/live/ws");
  assert.throws(() => liveSocketUrl("/api/v1", "http://demo.example"));
});

test("subscribers share one socket and hints require a ready frame", async (t) => {
  const { live, tickets, sockets } = setup(t);
  const first = [], second = [];
  const stopFirst = live.subscribe((event) => first.push(event));
  const stopSecond = live.subscribe((event) => second.push(event));
  await settle();
  assert.equal(tickets.length, 1);
  assert.equal(sockets.length, 1);
  const [socket] = sockets;
  socket.onopen();
  assert.deepEqual(socket.sent.map(JSON.parse), [{ ticket }]);
  frame(socket, "demos");
  frame(socket, "clips");
  frame(socket, "devices");
  frame(socket, "ready");
  frame(socket, "ready");
  frame(socket, "demos");
  frame(socket, "unknown");
  frame(socket, "notifications");
  frame(socket, "clips");
  frame(socket, "devices");
  assert.deepEqual(first, ["ready", "demos", "notifications", "clips", "devices"]);
  assert.deepEqual(second, first);
  stopFirst();
  assert.equal(socket.closed, undefined);
  stopSecond();
  assert.equal(socket.closed, true);
});

test("disconnect uses a fresh ticket and old sockets cannot send events after token rotation", async (t) => {
  let count = 0;
  const env = setup(t, async () => ({ enabled: true, ticket: (++count).toString().repeat(43) }));
  const events = [];
  env.live.subscribe((event) => events.push(event));
  await settle();
  env.sockets[0].onopen();
  frame(env.sockets[0], "ready");
  env.sockets[0].onclose();
  t.mock.timers.tick(3199);
  assert.equal(count, 1);
  t.mock.timers.tick(1);
  await settle();
  env.sockets[1].onopen();
  assert.notDeepEqual(env.sockets[0].sent, env.sockets[1].sent);
  frame(env.sockets[1], "ready");
  env.session("different session");
  frame(env.sockets[1], "notifications");
  await settle();
  assert.equal(env.sockets[1].closed, true);
  assert.equal(count, 3);
  assert.deepEqual(events, ["ready", "disconnected", "ready", "disconnected"]);
  env.session(null);
  assert.equal(env.sockets[2].closed, true);
});

test("disabled and hidden tabs avoid retrying or completing an old ticket request", async (t) => {
  let resolve;
  let count = 0;
  const env = setup(t, () => {
    count++;
    return count === 1 ? new Promise((done) => { resolve = done; }) : Promise.resolve({ enabled: false });
  });
  env.live.subscribe(() => {});
  env.hide(true);
  assert.equal(env.tickets[0].aborted, true);
  resolve({ enabled: true, ticket });
  await settle();
  assert.equal(env.sockets.length, 0);
  env.hide(false);
  await settle();
  env.hide(true);
  env.hide(false);
  t.mock.timers.tick(360_000);
  assert.equal(count, 2);
  assert.equal(env.sockets.length, 0);
});

test("a rate-limited ticket delays reconnection across visibility changes", async (t) => {
  const env = setup(t, async () => { throw Object.assign(new Error("wait"), { status: 429, retryAfter: 80 }); });
  env.live.subscribe(() => {});
  await settle();
  env.hide(true);
  env.hide(false);
  t.mock.timers.tick(79_999);
  assert.equal(env.tickets.length, 1);
  t.mock.timers.tick(1);
  assert.equal(env.tickets.length, 2);
  env.session(null);
});

test("hints coalesce, polling slows while ready and quick fallback resumes when disconnected", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  const reads = [];
  let complete;
  const update = createLiveRefresh({
    visible: () => true,
    fallbackMs: 2000,
    liveMs: 30_000,
    refresh: (signal) => {
      reads.push(signal);
      return new Promise((resolve) => { complete = () => resolve(2000); });
    },
  });
  update.onLive("ready", "demos");
  t.mock.timers.tick(1);
  update.onLive("demos", "demos");
  update.onLive("demos", "demos");
  update.onLive("notifications", "demos");
  assert.equal(reads.length, 1);
  complete();
  await settle();
  t.mock.timers.tick(500);
  assert.equal(reads.length, 2);
  complete();
  await settle();
  t.mock.timers.tick(4999);
  assert.equal(reads.length, 2);
  update.onLive("disconnected", "demos");
  t.mock.timers.tick(1);
  assert.equal(reads.length, 3);
  update.close();
  assert.equal(reads[2].aborted, true);
  complete();
  await settle();
  t.mock.timers.tick(32_000);
  assert.equal(reads.length, 3);
});

test("polling ignores hints until a rate limit expires and pauses while hidden", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  let reads = 0;
  let visible = true;
  const update = createLiveRefresh({
    visible: () => visible,
    fallbackMs: 2000,
    liveMs: 30_000,
    refresh: async () => {
      if (++reads === 1) throw Object.assign(new Error("wait"), { status: 429, retryAfter: 75 });
      return 2000;
    },
  });
  update.wake();
  t.mock.timers.tick(1);
  await settle();
  update.onLive("ready", "demos");
  t.mock.timers.tick(74_999);
  assert.equal(reads, 1);
  visible = false;
  t.mock.timers.tick(5);
  assert.equal(reads, 1);
  visible = true;
  update.wake();
  t.mock.timers.tick(1);
  assert.equal(reads, 2);
  update.close();
});

test("transient 503 tickets recover on the scheduled attempt", async (t) => {
  let calls = 0;
  const env = setup(t, async () => {
    if (++calls === 1) throw Object.assign(new Error("unavailable"), { status: 503 });
    return { enabled: true, ticket };
  });
  const events = [];
  env.live.subscribe((event) => events.push(event));
  await settle();
  assert.equal(env.sockets.length, 0);
  t.mock.timers.tick(3199);
  assert.equal(calls, 1);
  t.mock.timers.tick(1);
  await settle();
  assert.equal(calls, 2);
  frame(env.sockets[0], "ready");
  assert.deepEqual(events, ["ready"]);
  env.session(null);
});

test("an unresponsive socket closes after the handshake deadline", async (t) => {
  const env = setup(t);
  env.live.subscribe(() => {});
  await settle();
  t.mock.timers.tick(12_000);
  assert.equal(env.sockets[0].closed, true);
  assert.equal(env.tickets[0].aborted, true);
  env.session(null);
});

test("idle clips refresh on ready or a clip hint and poll only while pending", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1000 });
  let reads = 0;
  let pending = false;
  const update = createLiveRefresh({
    visible: () => true,
    fallbackMs: 4000,
    liveMs: 30_000,
    shouldPoll: () => pending,
    refresh: async () => {
      reads++;
      return 4000;
    },
  });
  update.onLive("ready", "clips");
  t.mock.timers.tick(1);
  await settle();
  t.mock.timers.tick(60_000);
  assert.equal(reads, 1);
  update.onLive("devices", "clips");
  t.mock.timers.tick(1);
  assert.equal(reads, 1);
  pending = true;
  update.onLive("clips", "clips");
  t.mock.timers.tick(1);
  await settle();
  assert.equal(reads, 2);
  t.mock.timers.tick(29_999);
  assert.equal(reads, 2);
  update.onLive("disconnected", "clips");
  t.mock.timers.tick(1);
  await settle();
  assert.equal(reads, 3);
  t.mock.timers.tick(4000);
  await settle();
  assert.equal(reads, 4);
  pending = false;
  update.onLive("clips", "clips");
  t.mock.timers.tick(500);
  await settle();
  assert.equal(reads, 5);
  update.onLive("disconnected", "clips");
  t.mock.timers.tick(60_000);
  assert.equal(reads, 5);
  update.close();
});
