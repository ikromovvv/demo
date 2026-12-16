import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { createPlaybackSession } from "./playback.ts";

test("playback keeps its clip identity while each retry or save retrieves a fresh signed URL", async (t) => {
  const signals = Array.from({ length: 3 }, () => new AbortController().signal);
  let requests = 0;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "https://demo.example/api/v1/matches/42/clips");
    assert.equal(init.signal, signals[requests]);
    requests += 1;
    return Response.json([
      { id: 3, url: "/wrong-clip.mp4" },
      { id: 7, url: `/clip.mp4?signature=${requests}`, options: { format: "4:3" } },
    ]);
  });
  const api = new Api("https://demo.example", "token");
  const clip = { matchId: 42, clipId: 7, url: "/clip.mp4?signature=old", format: "16:9" };
  const refresh = createPlaybackSession(api, clip);
  const opened = await refresh(signals[0]);
  assert.deepEqual(opened, {
    uri: "https://demo.example/clip.mp4?signature=1", format: "4:3",
  });
  // Simulate the card polling new props while the first playback is active.
  Object.assign(clip, { url: "/rotated.mp4", clipId: 3, matchId: 12 });
  assert.equal(requests, 1);
  assert.equal((await refresh(signals[1])).uri, "https://demo.example/clip.mp4?signature=2");
  assert.equal((await refresh(signals[2])).uri, "https://demo.example/clip.mp4?signature=3");
  assert.equal(opened.uri, "https://demo.example/clip.mp4?signature=1");
  assert.equal(requests, 3);
});

test("a missing private clip does not reopen its stale link and a direct video still plays", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json([]));
  const api = new Api("https://demo.example");
  const signal = new AbortController().signal;
  const url = "/expired.mp4";
  assert.equal((await createPlaybackSession(api, { matchId: 42, clipId: 7, url })(signal)).uri, "");
  assert.equal((await createPlaybackSession(api, { url: "/public.mp4" })(signal)).uri, "https://demo.example/public.mp4");
  assert.equal(fetch.mock.callCount(), 1);
});
