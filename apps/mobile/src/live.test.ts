import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, ApiError } from "./api.ts";
import { createLiveSession, createNotificationBadgeRefresh, liveOrigin, liveSocketUrl, subscribeLive } from "./live.ts";

const base = "https://demo.example/api/v1";
const token = "login-token";
const ticket = "a".repeat(43);
const tick = () => new Promise<void>((resolve) => setImmediate(resolve));

function fixture() {
  const api = new Api(base, token);
  const tickets: { signal?: AbortSignal; resolve: (result: unknown) => void; reject: (error: unknown) => void }[] = [];
  api.call = (path, body, method, signal) => {
    assert.equal(path, "/live/ticket");
    assert.deepEqual(body, {});
    assert.equal(method, "POST");
    return new Promise((resolve, reject) => tickets.push({ signal, resolve, reject }));
  };
  const sockets: FakeSocket[] = [];
  const timers = new Map<number, { callback: () => void; due: number }>();
  let seq = 0;
  let now = 0;
  class FakeSocket {
    sent: string[] = [];
    closed = false;
    onopen: (() => void) | null = null;
    onclose: (() => void) | null = null;
    onerror: (() => void) | null = null;
    onmessage: ((event: { data: unknown }) => void) | null = null;
    send(value: string) { this.sent.push(value); }
    close() { this.closed = true; }
    event(type: string) { this.onmessage?.({ data: JSON.stringify({ type }) }); }
  }
  const session = createLiveSession(api, token, {
    connect: () => {
      const socket = new FakeSocket();
      sockets.push(socket);
      return socket as unknown as WebSocket;
    },
    schedule: ((callback: () => void, delay: number) => {
      timers.set(++seq, { callback, due: now + delay });
      return seq;
    }) as typeof setTimeout,
    cancel: ((id?: number) => { if (id !== undefined) timers.delete(id); }) as typeof clearTimeout,
    now: () => now,
    random: () => 0,
  });
  const advance = (ms: number) => {
    now += ms;
    for (const [id, { callback, due }] of timers) {
      if (due <= now) { timers.delete(id); callback(); }
    }
  };
  return { api, session, sockets, tickets, timers, advance };
}

test("uses the API route and validates split-origin native configuration", () => {
  assert.equal(liveSocketUrl(base), "wss://demo.example/api/v1/live/ws");
  assert.equal(liveOrigin(base, undefined), "https://demo.example");
  assert.equal(liveOrigin(base, "https://web.example:5443/"), "https://web.example:5443");
  assert.equal(liveOrigin(base, "https://WEB.example:443/"), "https://web.example");
  for (const origin of ["https://web.example/path", "https://web.example?x", "https://user@web.example", "http://web.example", "wss://web.example", "https://web.example/\\"]) {
    assert.equal(liveOrigin(base, origin), null);
  }
});

test("one socket authenticates once and routes only authenticated events for its API", async () => {
  const { api, session, sockets, tickets } = fixture();
  const events: string[] = [];
  const stopNotifications = subscribeLive(api, "notifications", () => events.push("bell"));
  const demo = () => events.push("demo");
  subscribeLive(api, "demos", demo);
  subscribeLive(api, "clips", demo);
  subscribeLive(new Api(base, "another-login"), "demos", () => events.push("other"));
  session.setForeground(true);
  session.setForeground(true);
  assert.equal(tickets.length, 1);
  tickets[0].resolve({ enabled: true, ticket });
  await tick();
  const socket = sockets[0];
  socket.event("ready");
  socket.onopen?.();
  socket.onopen?.();
  socket.event("notifications");
  assert.deepEqual(events, []);
  assert.deepEqual(socket.sent, [JSON.stringify({ ticket })]);
  socket.event("ready");
  socket.event("ready");
  socket.event("demos");
  socket.event("unexpected");
  socket.event("notifications");
  stopNotifications();
  socket.event("notifications");
  assert.deepEqual(events, ["bell", "demo", "demo", "bell"]);
  session.dispose();
  assert.equal(socket.closed, true);
});

test("background aborts the ticket request and token replacement discards late frames", async () => {
  const { api, session, sockets, tickets } = fixture();
  let updates = 0;
  subscribeLive(api, "demos", () => updates++);
  session.setForeground(true);
  session.setForeground(false);
  assert.equal(tickets[0].signal?.aborted, true);
  tickets[0].resolve({ enabled: true, ticket });
  await tick();
  assert.equal(sockets.length, 0);
  session.setForeground(true);
  tickets[1].resolve({ enabled: true, ticket });
  await tick();
  const socket = sockets[0];
  const open = socket.onopen;
  socket.onopen?.();
  socket.event("ready");
  api.token = "replacement";
  open?.();
  socket.event("demos");
  assert.equal(updates, 1);
  assert.equal(socket.sent.length, 1);
  session.dispose();
  assert.equal(socket.closed, true);
});

test("reconnect uses a new ticket and waits out rate limits across foreground changes", async () => {
  const { advance, session, sockets, tickets } = fixture();
  session.setForeground(true);
  tickets[0].resolve({ enabled: true, ticket });
  await tick();
  const socket = sockets[0];
  socket.onopen?.();
  socket.event("ready");
  socket.onclose?.();
  assert.equal(socket.closed, true);
  advance(3999);
  assert.equal(tickets.length, 1);
  advance(1);
  assert.equal(tickets.length, 2);
  tickets[1].reject(new ApiError("Rate limit", 429));
  await tick();
  session.setForeground(false);
  session.setForeground(true);
  advance(59_999);
  assert.equal(tickets.length, 2);
  advance(1);
  const next = "b".repeat(43);
  tickets[2].resolve({ enabled: true, ticket: next });
  await tick();
  sockets[1].onopen?.();
  assert.deepEqual(sockets[1].sent, [JSON.stringify({ ticket: next })]);
  session.dispose();
});

test("disabled server never connects or retries during the session", async () => {
  const { advance, session, sockets, tickets, timers } = fixture();
  session.setForeground(true);
  tickets[0].resolve({ enabled: false });
  await tick();
  advance(120_000);
  session.setForeground(false);
  session.setForeground(true);
  assert.equal(timers.size, 0);
  assert.equal(tickets.length, 1);
  assert.equal(sockets.length, 0);
  session.dispose();
});

test("stuck badge read is aborted at its deadline and its late reply cannot overwrite the replacement", async () => {
  const api = new Api(base, token);
  const requests: { signal?: AbortSignal; resolve: (unread: number) => void }[] = [];
  const timers = new Set<() => void>();
  const badges: number[] = [];
  api.notifications = (signal) => new Promise((resolve) => requests.push({
    signal,
    resolve: (unread) => resolve({ results: [], unread }),
  }));
  const badge = createNotificationBadgeRefresh(api, () => true, (unread) => badges.push(unread), ((callback: () => void, delay: number) => {
    assert.equal(delay, 12_000);
    timers.add(callback);
    return callback;
  }) as unknown as typeof setTimeout, ((timer: () => void) => timers.delete(timer)) as typeof clearTimeout);
  badge.refresh();
  badge.refresh();
  badge.refresh();
  assert.equal(requests.length, 1);
  [...timers][0]();
  assert.equal(requests[0].signal?.aborted, true);
  assert.equal(requests.length, 2);
  requests[1].resolve(5);
  requests[0].resolve(1);
  await tick();
  assert.deepEqual(badges, [5]);
  assert.equal(timers.size, 0);
  badge.refresh();
  badge.reset();
  assert.equal(requests[2].signal?.aborted, true);
  assert.equal(timers.size, 0);
});
