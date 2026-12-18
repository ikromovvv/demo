import { test } from "node:test";
import assert from "node:assert/strict";
import { Api } from "./api.ts";
import { createFaceitImports, faceitMatchDetails, hasPendingImports, history, importMatch, telegramStatus, telegramURL, telegramUnlink, type FaceitSnapshot } from "./integrations.ts";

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
  assert.deepEqual(calls, ["GET https://demo.example/api/v1/faceit/matches?sparse=1", "POST https://demo.example/api/v1/faceit/matches/1-abc/import"]);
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

const tick = () => new Promise<void>(resolve => setImmediate(resolve));
const faceitRow = (state: "importing" | "failed" | null, matchId: number | null = null) => ({
  faceit_match_id: "faceit-1", match_id: matchId, map: "de_mirage", finished_at: null, import_state: state, score: null,
});
const matches = (state: "importing" | "failed" | null, matchId: number | null = null) =>
  Response.json({ linked: true, results: [faceitRow(state, matchId)] });

test("FACEIT rows show reported details and remain identifiable when they're missing", () => {
  const row = faceitRow("importing");
  assert.deepEqual(faceitMatchDetails(row), { title: "de_mirage", date: null });
  for (const finished_at of [null, 0, -1, Infinity, 1e20]) {
    assert.deepEqual(faceitMatchDetails({ ...row, map: "", finished_at }), { title: "FACEIT", date: null });
  }
  assert.deepEqual(faceitMatchDetails({ ...row, score: [0, 0], finished_at: 1760000000 }), {
    title: "de_mirage · 0 – 0", date: new Date("2025-10-09T08:53:20.000Z"),
  });
});

test("only pending imports poll, survive upstream outages and refresh match list once", async t => {
  const api = new Api("https://demo.example", "owner");
  const replies = [matches(null), matches("importing"), Response.json({ linked: true, error: "unavailable", results: [] }),
    matches(null), matches(null)];
  let reads = 0;
  let terminal = 0;
  let snapshot: FaceitSnapshot;
  t.mock.method(globalThis, "fetch", async (_, init) => {
    assert.equal(init.method, "GET");
    assert.ok(init.signal instanceof AbortSignal);
    return replies[reads++];
  });
  const panel = createFaceitImports(api, data => { snapshot = data; }, () => terminal++);
  t.after(panel.close);
  panel.resume();
  await tick();
  panel.poll();
  await tick();
  assert.equal(reads, 1);
  panel.refresh();
  await tick();
  panel.poll();
  await tick();
  assert.equal(snapshot!.unavailable, true);
  assert.equal(hasPendingImports(snapshot!.data), true);
  assert.equal(terminal, 0);
  panel.poll();
  await tick();
  assert.equal(snapshot!.unavailable, false);
  assert.equal(snapshot!.data?.results[0].match_id, null);
  assert.equal(terminal, 1);
  panel.poll();
  panel.refresh();
  await tick();
  assert.equal(reads, 5);
  assert.equal(terminal, 1);
});

test("parallel polls are coalesced and stale reads cannot undo a successful import", async t => {
  const api = new Api("https://demo.example", "owner");
  const calls: string[] = [];
  let finishRead: (response: Response) => void;
  let finishPost: (response: Response) => void;
  let terminal = 0;
  let snapshot: FaceitSnapshot;
  t.mock.method(globalThis, "fetch", async (_, init) => {
    calls.push(init.method);
    if (init.method === "POST") return new Promise<Response>(resolve => { finishPost = resolve; });
    if (calls.length === 2) return new Promise<Response>(resolve => { finishRead = resolve; });
    return calls.length === 1 ? matches(null) : matches(null, 9);
  });
  const panel = createFaceitImports(api, data => { snapshot = data; }, () => terminal++);
  t.after(panel.close);
  panel.resume();
  await tick();
  panel.refresh();
  await tick();
  const action = panel.start("faceit-1");
  await panel.start("faceit-1");
  finishPost!(Response.json({ state: "importing" }));
  await action;
  panel.poll();
  panel.poll();
  assert.equal(hasPendingImports(snapshot!.data), true);
  assert.deepEqual(calls, ["GET", "GET", "POST"]);
  finishRead!(matches(null));
  await tick();
  assert.deepEqual(calls, ["GET", "GET", "POST", "GET"]);
  assert.equal(snapshot!.data?.results[0].match_id, 9);
  assert.equal(terminal, 1);
});

test("background and account changes discard old history and stop its polling", async t => {
  const api = new Api("https://demo.example", "owner");
  const signals: AbortSignal[] = [];
  const replies: ((response: Response) => void)[] = [];
  let snapshots = 0;
  let terminal = 0;
  t.mock.method(globalThis, "fetch", async (_, init) => {
    signals.push(init.signal);
    return new Promise<Response>(resolve => { replies.push(resolve); });
  });
  const panel = createFaceitImports(api, () => snapshots++, () => terminal++);
  t.after(panel.close);
  panel.resume();
  await tick();
  replies[0](matches("importing"));
  await tick();
  panel.poll();
  await tick();
  panel.pause();
  assert.equal(signals[1].aborted, true);
  replies[1](matches(null, 9));
  panel.poll();
  await tick();
  assert.equal(signals.length, 2);
  assert.equal(snapshots, 1);
  panel.resume();
  await tick();
  api.token = "another-account";
  replies[2](matches(null, 9));
  panel.poll();
  await tick();
  assert.equal(snapshots, 1);
  assert.equal(terminal, 0);
});

test("a timed-out import aborts and requires history reconciliation before retry", async t => {
  const api = new Api("https://demo.example", "owner");
  let postCount = 0;
  let reads = 0;
  let snapshot: FaceitSnapshot;
  let postSignal: AbortSignal;
  let finishRead: (response: Response) => void;
  t.mock.method(globalThis, "fetch", async (_, init) => {
    if (init.method === "POST") {
      postCount++;
      if (postCount === 1) {
        postSignal = init.signal;
        return new Promise<Response>(() => {});
      }
      return Response.json({ code: "downloads_scope" }, { status: 403 });
    }
    return ++reads === 1 ? matches(null) : new Promise<Response>(resolve => { finishRead = resolve; });
  });
  const panel = createFaceitImports(api, data => { snapshot = data; }, () => {}, 30);
  t.after(panel.close);
  panel.resume();
  await tick();
  await panel.start("faceit-1");
  assert.equal(postSignal!.aborted, true);
  assert.equal(snapshot!.unavailable, true);
  assert.equal(snapshot!.busy, false);
  await panel.start("faceit-1");
  assert.equal(postCount, 1);
  finishRead!(matches(null));
  await tick();
  await panel.start("faceit-1");
  assert.equal(postCount, 2);
  assert.equal(snapshot!.notice, "manual");
});

test("a POST completing while paused refreshes only after return to foreground", async t => {
  const api = new Api("https://demo.example", "owner");
  let terminal = 0;
  let reads = 0;
  let finishPost: (response: Response) => void;
  t.mock.method(globalThis, "fetch", async (_, init) => {
    if (init.method === "POST") return new Promise<Response>(resolve => { finishPost = resolve; });
    return ++reads === 1 ? matches(null) : matches(null, 9);
  });
  const panel = createFaceitImports(api, () => {}, () => terminal++);
  t.after(panel.close);
  panel.resume();
  await tick();
  const action = panel.start("faceit-1");
  panel.pause();
  finishPost!(Response.json({ state: "done" }));
  await action;
  assert.equal(reads, 1);
  assert.equal(terminal, 0);
  panel.resume();
  await tick();
  assert.equal(reads, 2);
  assert.equal(terminal, 1);
});

test("a timer tick during a slow terminal history read does not queue another request", async t => {
  const api = new Api("https://demo.example", "owner");
  let reads = 0;
  let terminal = 0;
  let finishRead: (response: Response) => void;
  t.mock.method(globalThis, "fetch", async () => {
    if (++reads === 1) return matches("importing");
    if (reads === 2) return new Promise<Response>(resolve => { finishRead = resolve; });
    return Response.json({ error: "unavailable", linked: true, results: [] });
  });
  const panel = createFaceitImports(api, () => {}, () => terminal++);
  t.after(panel.close);
  panel.resume();
  await tick();
  panel.poll();
  await tick();
  panel.poll();
  finishRead!(matches(null, 9));
  await tick();
  assert.equal(reads, 2);
  assert.equal(terminal, 1);
});

test("malformed successful import responses reconcile against active or completed history", async t => {
  for (const [reply, expectedNotice, expectedTerminal] of [
    [matches("importing"), "started", 0], [matches(null, 9), "existing", 1],
  ] as const) {
    await t.test(expectedNotice, async t => {
      const api = new Api("https://demo.example", "owner");
      let reads = 0;
      let snapshot: FaceitSnapshot;
      let terminal = 0;
      t.mock.method(globalThis, "fetch", async (_, init) => {
        if (init.method === "POST") return Response.json({ state: "unknown" });
        return ++reads === 1 ? matches(null) : reply;
      });
      const panel = createFaceitImports(api, data => { snapshot = data; }, () => terminal++);
      t.after(panel.close);
      panel.resume();
      await tick();
      await panel.start("faceit-1");
      await tick();
      assert.equal(reads, 2);
      assert.equal(snapshot!.notice, expectedNotice);
      assert.equal(snapshot!.unavailable, false);
      assert.equal(terminal, expectedTerminal);
    });
  }
});
