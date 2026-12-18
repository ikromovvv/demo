import assert from "node:assert/strict";
import test from "node:test";
import { Api, type BoardRow, type Leaderboard } from "./api.ts";
import { leaderboardExclusions, leaderboardPage, leaderboardPath, LeaderboardReader, offsetForRank, paginatedLeaderboard } from "./leaderboardData.ts";
import { show } from "./logic.ts";

const empty = (total: number): Leaderboard => ({ total, min_matches: 5, results: [], me: null });

test("leaderboard uses bounded page paths and global 1-based rank offsets", () => {
  assert.equal(leaderboardPath(0), "/leaderboard?limit=25&offset=0");
  assert.equal(leaderboardPath(50), "/leaderboard?limit=25&offset=50");
  assert.deepEqual([null, 0, 1, 25, 26, 50, 51].map(offsetForRank), [null, null, 0, 0, 25, 25, 50]);
});

test("first, final and unranked pages expose accurate ranges and directions", () => {
  assert.deepEqual(leaderboardPage(0, 51, 25), { first: 1, last: 25, previous: null, next: 25 });
  assert.deepEqual(leaderboardPage(25, 50, 25), { first: 26, last: 50, previous: 0, next: null });
  assert.deepEqual(leaderboardPage(50, 51, 1), { first: 51, last: 51, previous: 25, next: null });
  assert.deepEqual(leaderboardPage(0, 0, 0), { first: 0, last: 0, previous: null, next: null });
  assert.equal(show(null, 2), "–");
  assert.equal(show(0, 2), "0.00");
});

test("leaderboard Api forwards the page and abort signal", async () => {
  const api = new Api("https://example.invalid");
  const signal = new AbortController().signal;
  api.call = async <T>(...args: Parameters<Api["call"]>) => {
    assert.deepEqual(args, ["/leaderboard?limit=25&offset=25", undefined, "GET", signal]);
    return empty(31) as T;
  };
  assert.equal((await api.leaderboard(25, signal)).total, 31);
});

test("legacy API response slices the full board without losing global rank", async () => {
  const api = new Api("https://example.invalid");
  const results: BoardRow[] = Array.from({ length: 52 }, (_, i) => ({
    rank: i + 1, user: `name-${i}`, matches: 5, kd: 0, adr: null, rating: 0, me: i === 50,
  }));
  const me = { user: "name-50", matches: 5, needs: 0, kd: 0, adr: null, rating: 0, me: true };
  api.call = async <T>() => ({ min_matches: 5, results, me }) as T;
  const page = await api.leaderboard(25);
  assert.equal(page.total, 52);
  assert.equal(page.me?.rank, 51);
  assert.deepEqual(page.results, results.slice(25, 50));
  const finalPage = await api.leaderboard(50);
  assert.deepEqual(finalPage.results, results.slice(50));
  assert.equal(finalPage.results[0].rating, 0);
  assert.equal(finalPage.results[0].adr, null);
  assert.equal(paginatedLeaderboard({ min_matches: 5, results: [], me }, 0).me?.rank, null);
});

test("malformed totals and oversized modern pages fail before reaching the UI", () => {
  for (const total of [NaN, -1, 12.5, "30", null]) {
    assert.throws(() => paginatedLeaderboard(empty(total as number), 0), /Invalid leaderboard page/);
  }
  const row: BoardRow = { rank: 26, user: "user", matches: 5, kd: 0, adr: null, rating: 0, me: false };
  assert.throws(() => paginatedLeaderboard({ ...empty(26), results: [row, row] }, 25), /Invalid leaderboard page/);
});

function session(leaderboard: Api["leaderboard"]) {
  const api = new Api("https://example.invalid", "owner");
  api.leaderboard = leaderboard;
  return api;
}

test("paging aborts a slow request so earlier dashboard data cannot overwrite the new page", async () => {
  const reader = new LeaderboardReader();
  const published: number[] = [];
  let release!: (value: Leaderboard) => void;
  let oldSignal: AbortSignal | undefined;
  const old = new Promise<Leaderboard>((resolve) => { release = resolve; });
  const api = session(async (offset, signal) => {
    if (offset === 0) { oldSignal = signal; return old; }
    return empty(60);
  });
  const record = (_: Leaderboard, offset: number) => published.push(offset);
  const unexpected = () => assert.fail("Unexpected request error");
  const older = reader.read(api, 0, record, unexpected);
  await reader.read(api, 25, record, unexpected);
  assert.equal(oldSignal?.aborted, true);
  release(empty(60));
  await older;
  assert.deepEqual(published, [25]);
});

test("reader resets a page removed by visibility changes and ignores late errors after logout", async () => {
  const reader = new LeaderboardReader();
  const paths: number[] = [];
  await reader.read(session(async (offset) => {
    paths.push(offset);
    return empty(10);
  }), 50, (board, offset) => {
    assert.equal(board.total, 10);
    assert.equal(offset, 0);
  }, () => assert.fail("Unexpected request error"));
  assert.deepEqual(paths, [50, 0]);

  let reject!: (error: Error) => void;
  const old = new Promise<Leaderboard>((_, fail) => { reject = fail; });
  const aborted = reader.read(session(() => old), 0, () => assert.fail("Unexpected data"), () => assert.fail("Stale error"));
  reader.invalidate();
  reject(new Error("expired request"));
  await aborted;
});

test("only personal rows carry reported exclusions and no counts are inferred for legacy data", () => {
  const me = { user: "player", matches: 0, needs: 5, kd: null, adr: null, rating: null, me: true };
  const privateData = { ...me, excluded: { unverified: 3, risk: 0, flagged: 1 }, public: false };
  const page = paginatedLeaderboard({ ...empty(0), me: privateData }, 0);
  assert.equal(page.me?.public, false);
  assert.deepEqual(leaderboardExclusions(page.me), { total: 4, unverified: 3, risk: 0, flagged: 1 });
  const legacyPage = paginatedLeaderboard({ min_matches: 5, results: [], me }, 0);
  assert.equal(leaderboardExclusions(legacyPage.me), null);
  assert.equal(legacyPage.me?.public, undefined);
  assert.equal(leaderboardExclusions(null), null);
});

test("malformed ranking, stats and personal detail never reach the UI", () => {
  const row: BoardRow = { rank: 1, user: "player", matches: 5, kd: 0, adr: null, rating: 0, me: false };
  for (const invalid of [null, { ...row, rank: 2 }, { ...row, matches: -1 }, { ...row, user: {} }, { ...row, rating: "0" }]) {
    assert.throws(() => paginatedLeaderboard({ ...empty(1), results: [invalid as BoardRow] }, 0), /Invalid leaderboard rows/);
  }
  const mine = { ...row, me: true, needs: 0 };
  for (const invalid of [{ ...mine, public: "false" }, { ...mine, excluded: { unverified: "3" } }, { ...mine, rank: 2 }]) {
    assert.throws(() => paginatedLeaderboard({ ...empty(1), me: invalid as Leaderboard["me"] }, 0), /Invalid personal leaderboard data/);
  }
});

test("timeout aborts a stalled page and retry can publish without a late update", async () => {
  const reader = new LeaderboardReader(10);
  let signal: AbortSignal | undefined;
  let release!: (value: Leaderboard) => void;
  const api = session(async (_, requestedSignal) => {
    signal = requestedSignal;
    return new Promise((resolve) => { release = resolve; });
  });
  let errors = 0;
  const published: number[] = [];
  const onData = (_: Leaderboard, offset: number) => published.push(offset);
  const onError = () => { errors++; };
  await reader.read(api, 25, onData, onError);
  assert.equal(signal?.aborted, true);
  assert.equal(errors, 1);
  api.leaderboard = async () => empty(60);
  await reader.read(api, 25, onData, onError);
  release(empty(60));
  await new Promise(setImmediate);
  assert.deepEqual(published, [25]);
  assert.equal(errors, 1);
});

test("changing the token prevents old personal data and page fallback", async () => {
  const reader = new LeaderboardReader();
  let release!: (value: Leaderboard) => void;
  const offsets: number[] = [];
  const api = session(async (offset) => {
    offsets.push(offset);
    return new Promise((resolve) => { release = resolve; });
  });
  const pending = reader.read(api, 50, () => assert.fail("Stale data"), () => assert.fail("Stale error"));
  api.token = "different";
  release(empty(0));
  await pending;
  assert.deepEqual(offsets, [50]);
});
