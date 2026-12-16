import assert from "node:assert/strict";
import test from "node:test";
import { ApiError, type Api, type TeamAnalytics, type TeamDetail, type TeamRow } from "./api.ts";
import { canCompareTeams, comparisonDate, comparisonLabels, comparisonPath, otherComparisonTeams, playerComparisonOptions, TeamReader, validComparison, type ComparisonSide } from "./teamComparison.ts";

test("compare URLs use a single shared window and reject duplicate and missing sides", () => {
  assert.equal(comparisonPath(7, "players", 4, 9, 30), "/auth/teams/7/compare?kind=players&left=4&right=9&days=30");
  assert.equal(comparisonPath(7, "teams", null, 9, 90), "/auth/teams/7/compare?kind=teams&right=9&days=90");
  assert.equal(comparisonPath(7, "players", 4, 4, 7), null);
  assert.equal(comparisonPath(7, "players", 4, null, 7), null);
  assert.equal(comparisonPath(7, "teams", null, 7, 90), null);
});

test("player options honor both current roster consent and viewer-specific sharing", () => {
  const team: TeamDetail = { id: 7, name: "Team", tag: "TE", my_role: "coach", my_user_id: 1, my_share_stats: false, roster: [
    { user_id: 1, name: "Coach", role: "coach", share_stats: true },
    { user_id: 2, name: "Owner", role: "owner", share_stats: true },
    { user_id: 3, name: "Blocked", role: "member", share_stats: true },
    { user_id: 4, name: "Opted out", role: "member", share_stats: false },
  ] };
  const stats: TeamAnalytics = { team: null, members: [
    { user_id: 1, name: "Coach", shared: true },
    { user_id: 2, name: "Owner", shared: true, career: null },
    { user_id: 3, name: "Blocked", shared: false },
    { user_id: 4, name: "Opted out", shared: true },
  ] };
  assert.deepEqual(playerComparisonOptions(team, stats).map((player) => player.user_id), [2]);
  assert.deepEqual(playerComparisonOptions(team, null), []);
  assert.deepEqual(playerComparisonOptions({ ...team, my_role: "member" }, stats), []);
  stats.members[1].shared = false;
  assert.deepEqual(playerComparisonOptions(team, stats), []);
});

test("team choices require an owner or coach role and exclude the current team", () => {
  const base = { name: "Team", tag: "TE", members: 3 };
  const teams: TeamRow[] = [
    { ...base, id: 7, role: "owner" }, { ...base, id: 8, role: "owner" },
    { ...base, id: 9, role: "coach" }, { ...base, id: 10, role: "member" },
  ];
  assert.deepEqual(teams.map((team) => canCompareTeams(team.role)), [true, true, true, false]);
  assert.deepEqual(otherComparisonTeams(teams, 7).map((team) => team.id), [8, 9]);
});

test("result must match the requested period and sides before display", () => {
  const side: ComparisonSide = { id: 1, name: "First", matches: 0, players: 0, kd: null, adr: null, rating: null, kast_pct: null, hs_pct: null };
  const result = {
    kind: "players", days: 7, start: "2026-12-09T12:00:00Z", end: "2026-12-16T12:00:00Z",
    formula: "hltv_1_0", left: side, right: { ...side, id: 2 },
  } as const;
  assert.equal(validComparison(result, "players", 7, 1, 2), true);
  assert.equal(validComparison(result, "players", 7, 2, 1), false);
  assert.equal(validComparison(result, "players", 90, 1, 2), false);
  assert.equal(validComparison(result, "teams", 7, 1, 2), false);
  assert.equal(validComparison(null, "players", 7, 1, 2), false);
});

test("duplicate option and result labels identify each side by id", () => {
  assert.deepEqual(comparisonLabels([{ id: 1, name: "Player" }, { id: 4, name: "player" }, { id: 5, name: "Other" }]), [
    { id: "1", label: "Player (#1)" }, { id: "4", label: "player (#4)" }, { id: "5", label: "Other" },
  ]);
  assert.deepEqual(comparisonLabels([{ id: 2, name: "[X] Team" }, { id: 3, name: "[X] Team" }]), [
    { id: "2", label: "[X] Team (#2)" }, { id: "3", label: "[X] Team (#3)" },
  ]);
});

test("comparison dates contain numeric UTC day and month in English and Uzbek", () => {
  for (const lang of ["en", "uz"] as const) {
    const date = comparisonDate("2026-12-01T01:00:00+05:00", lang);
    assert.match(date, /^[0-9./\-\s]+$/);
    for (const part of ["2026", "11", "30"]) assert.ok(date.includes(part));
  }
});

test("a refresh ignores an obsolete analytics response and reports failure as unavailable", async () => {
  const reader = new TeamReader();
  const seen: { id: number; stats: unknown }[] = [];
  let release!: (value: TeamAnalytics) => void;
  let releaseAnalyticsStart!: () => void;
  const oldAnalytics = new Promise<TeamAnalytics>((resolve) => { release = resolve; });
  const started = new Promise<void>((resolve) => { releaseAnalyticsStart = resolve; });
  let oldSignal: AbortSignal | undefined;
  const api = {
    call: async <T>(path: string, _?: unknown, __?: string, signal?: AbortSignal) => {
      if (path === "/auth/teams/1/analytics") {
        oldSignal = signal;
        releaseAnalyticsStart();
        return await oldAnalytics as T;
      }
      if (path.endsWith("/analytics")) throw new Error("offline");
      return { id: path.endsWith("/1") ? 1 : 2 } as T;
    },
  } satisfies Pick<Api, "call">;
  const record = ({ team, stats }: { team: TeamDetail; stats: TeamAnalytics | null }) => seen.push({ id: team.id, stats });
  const error = () => assert.fail("unexpected team error");
  const old = reader.read(api, 1, record, error);
  await started;
  await reader.read(api, 2, record, error);
  assert.equal(oldSignal?.aborted, true);
  release({ team: null, members: [] });
  await old;
  assert.deepEqual(seen, [{ id: 2, stats: null }]);
});

test("team access denial has a dedicated state distinct from connection failure", async () => {
  const reader = new TeamReader();
  const problems: string[] = [];
  for (const failure of [new ApiError("private", 403), new ApiError("private", 404), new Error("offline")]) {
    await reader.read({ call: async () => { throw failure; } }, 1, () => assert.fail("unexpected team data"), (problem) => problems.push(problem));
  }
  assert.deepEqual(problems, ["permission", "permission", "offline"]);
});
