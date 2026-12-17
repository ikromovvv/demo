import assert from "node:assert/strict";
import test from "node:test";
import { Api, type BoardRow, type Leaderboard } from "./api.ts";
import { leaderboardPage, leaderboardPath, LeaderboardReader, offsetForRank, paginatedLeaderboard } from "./leaderboardData.ts";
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

test("paging aborts a slow request so earlier dashboard data cannot overwrite the new page", async () => {
  const reader = new LeaderboardReader();
  const published: number[] = [];
  let release!: (value: Leaderboard) => void;
  let oldSignal: AbortSignal | undefined;
  const old = new Promise<Leaderboard>((resolve) => { release = resolve; });
  const api = { leaderboard: async (offset: number, signal?: AbortSignal) => {
    if (offset === 0) { oldSignal = signal; return old; }
    return empty(60);
  } };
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
  await reader.read({ leaderboard: async (offset) => {
    paths.push(offset);
    return empty(10);
  } }, 50, (board, offset) => {
    assert.equal(board.total, 10);
    assert.equal(offset, 0);
  }, () => assert.fail("Unexpected request error"));
  assert.deepEqual(paths, [50, 0]);

  let reject!: (error: Error) => void;
  const old = new Promise<Leaderboard>((_, fail) => { reject = fail; });
  const aborted = reader.read({ leaderboard: () => old }, 0, () => assert.fail("Unexpected data"), () => assert.fail("Stale error"));
  reader.invalidate();
  reject(new Error("expired request"));
  await aborted;
});
