import assert from "node:assert/strict";
import test from "node:test";
import { Api } from "./api.ts";
import { replayStrings } from "./match/replayStrings.ts";
import { killTimeline, lastBombEnd, loadRoundReplay, replaySeek, type RoundData, type RoundResult } from "./roundReplay.ts";

const replay: RoundData = {
  map: "de_mirage", tickrate: 128, step: 32, bounds: [0, 0, 2, 2], t: [100, 800], p: {},
  t_players: ["a"], ct_players: ["v"], names: { a: "Player A" },
  events: [],
  kills: [
    { attacker: null, victim: "v", tick: 612, weapon: "", headshot: false },
    { attacker: "a", victim: "v", tick: 228, weapon: "ak47", headshot: true },
  ],
};

test("kill seeks use tickrate and clamp to the sampled round", () => {
  assert.equal(replaySeek(228, 100, 700, 128), 0);
  assert.equal(replaySeek(612, 100, 700, 128), 128);
  assert.equal(replaySeek(2000, 100, 700, 128), 700);
  assert.deepEqual(killTimeline(replay, "Unknown"), [
    { tick: 228, description: "Player A → Unknown · ak47", time: "0:01" },
    { tick: 612, description: "Unknown → Unknown", time: "0:04" },
  ]);
  assert.equal(replay.kills[0].tick, 612);
});

test("bomb end includes the current tick and ignores future events", () => {
  const events = (["explode", "defuse", "plant"] as const).map((kind, i) => ({ kind, tick: 30 - 10 * i, end: null, x: 0, y: 0 }));
  assert.equal(lastBombEnd(events, 19), -Infinity);
  assert.equal(lastBombEnd(events, 20), 20);
  assert.equal(lastBombEnd(events, 30), 30);
});

test("missing replay, storage denial and transient errors have distinct outcomes", async (t) => {
  const api = new Api("https://demo.example", "account");
  const responses = [
    Response.json({}, { status: 404 }),
    Response.json({ code: "replay_storage_full" }, { status: 403 }),
    Response.json({}, { status: 503 }),
    new Response('{"t":'),
    Response.json(replay),
  ];
  t.mock.method(globalThis, "fetch", async () => responses.shift()!);
  async function load() {
    return new Promise<RoundResult>((resolve) => loadRoundReplay(api, 2, "1", resolve));
  }
  assert.deepEqual(await load(), { error: "missing" });
  assert.deepEqual(await load(), { error: "replayStorage.full" });
  assert.deepEqual(await load(), { error: "failed" });
  assert.deepEqual(await load(), { error: "failed" });
  assert.deepEqual(await load(), { data: replay });
});

test("malformed nested responses never reach the playback renderer", async (t) => {
  const api = new Api("https://demo.example", "account");
  const responses = [
    Response.json({ ...replay, kills: [null] }),
    Response.json({ ...replay, events: [null] }),
    Response.json({ ...replay, names: { a: 42 } }),
    Response.json({ ...replay, events: [{ kind: "plant", tick: 228, end: null, x: 0, y: 0 }] }),
  ];
  t.mock.method(globalThis, "fetch", async () => responses.shift()!);
  const load = () => new Promise<RoundResult>((resolve) => loadRoundReplay(api, 2, "1", resolve));
  for (let attempt = 0; attempt < 3; attempt++) {
    assert.deepEqual(await load(), { error: "failed" });
  }
  const result = await load();
  assert.ok("data" in result);
  assert.equal(result.data.kills[0].attacker, null);
  assert.equal(result.data.events[0].kind, "plant");
});

test("timeout aborts transport and ignores its late response", async (t) => {
  const api = new Api("https://demo.example", "account");
  let signal: AbortSignal | null | undefined;
  let complete!: (response: Response) => void;
  t.mock.method(globalThis, "fetch", (_url: string, init?: RequestInit) => {
    signal = init?.signal;
    return new Promise<Response>((resolve) => { complete = resolve; });
  });
  const results: RoundResult[] = [];
  await new Promise<void>((resolve) => loadRoundReplay(api, 2, "1", (result) => {
    results.push(result);
    resolve();
  }, 10));
  assert.equal(signal?.aborted, true);
  complete(Response.json(replay));
  await new Promise(setImmediate);
  assert.deepEqual(results, [{ error: "failed" }]);
});

test("closing the round or replacing the account suppresses stale responses", async (t) => {
  const api = new Api("https://demo.example", "account");
  const requests: { signal: AbortSignal | null | undefined; complete: (response: Response) => void }[] = [];
  t.mock.method(globalThis, "fetch", (_url: string, init?: RequestInit) => new Promise<Response>((complete) => {
    requests.push({ signal: init?.signal, complete });
  }));
  const results: RoundResult[] = [];
  const close = loadRoundReplay(api, 2, "1", (result) => results.push(result));
  close();
  assert.equal(requests[0].signal?.aborted, true);
  const closeNew = loadRoundReplay(api, 2, "2", (result) => results.push(result));
  t.after(closeNew);
  api.token = "other";
  for (const request of requests) request.complete(Response.json(replay));
  await new Promise(setImmediate);
  assert.deepEqual(results, []);
});


test("every replay language includes round loading, error and timeline copy", () => {
  const keys = ["loadingRound", "roundError", "killTimeline", "seekKill", "unknown"] as const;
  assert.equal(Object.keys(replayStrings).length, 8);
  for (const [locale, strings] of Object.entries(replayStrings)) {
    for (const key of keys) {
      assert.ok(strings[key].trim(), `${locale} missing ${key}`);
      if (locale !== "en") assert.notEqual(strings[key], replayStrings.en[key]);
    }
  }
});
