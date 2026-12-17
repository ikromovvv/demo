const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flush } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const { API_URL, compareTeam } = require("../lib/api.ts");
const comparisons = require("../lib/team-comparison.ts");

const analytics = { team: null, members: [
  { user_id: 7, name: "Player A", role: "owner", shared: true },
  { user_id: 8, name: "Player B", role: "member", shared: true },
  { user_id: 9, name: "Hidden Player", role: "member", shared: false },
  { user_id: 10, name: "Coach", role: "coach", shared: true },
] };

test("comparison submits distinct, eligible IDs and fixed time windows", async (t) => {
  assert.deepEqual(comparisons.comparisonPlayers(analytics).map(({ user_id }) => user_id), [7, 8]);
  assert.deepEqual(comparisons.comparisonTeams([{ id: 1, role: "coach" }, { id: 2, role: "owner" }, { id: 3, role: "member" }], 1).map(({ id }) => id), [2]);
  assert.equal(comparisons.comparisonSelection("players", 7, 7, 30, [7, 8]), null);
  assert.equal(comparisons.comparisonSelection("players", 7, 9, 30, [7, 8]), null);
  assert.equal(comparisons.comparisonSelection("players", 7, 8, 3, [7, 8]), null);

  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  const signal = new AbortController().signal;
  await compareTeam(1, comparisons.comparisonSelection("players", 7, 8, 30, [7, 8]), signal);
  await compareTeam(1, comparisons.comparisonSelection("teams", 0, 2, 90, [2]), signal);
  const requests = fetch.mock.calls.map(({ arguments: [url, init] }) => {
    const path = new URL(url, "https://app.test");
    assert.equal(init.signal, signal);
    assert.equal(init.cache, "no-store");
    assert.equal(path.pathname, new URL(`${API_URL}/auth/teams/1/compare`, "https://app.test").pathname);
    return Object.fromEntries(path.searchParams);
  });
  assert.deepEqual(requests, [
    { kind: "players", left: "7", right: "8", days: "30" },
    { kind: "teams", right: "2", days: "90" },
  ]);
});

test("null metrics stay unavailable while valid zero and percentage values are formatted", () => {
  assert.equal(comparisons.comparisonValue(null, "en", 2), null);
  assert.equal(comparisons.comparisonValue(NaN, "en", 2), null);
  assert.equal(comparisons.comparisonValue(0, "en", 2), "0.00");
  assert.equal(comparisons.comparisonValue(0, "en", 1, true), "0.0%");
  assert.equal(comparisons.comparisonValue(78.2, "en", 1, true), "78.2%");
  assert.equal(comparisons.comparisonDate("2026-11-16T00:00:00Z", "uz"), "16.11.2026");
  assert.equal(comparisons.comparisonDate("2026-11-16T01:30:00+02:00", "uz"), "15.11.2026");
  assert.equal(comparisons.comparisonDate("2026-11-16T01:30:00+02:00", "uz-UZ"), "15.11.2026");
  assert.match(comparisons.comparisonDate("2026-11-16T01:30:00+02:00", "ru-RU"), /^15 нояб\./);
  assert.equal(comparisons.comparisonValue(78.2, "ru-RU", 1, true), "78,2\u00a0%");
  assert.equal(comparisons.comparisonDate("invalid", "uz"), null);
});

test("a changed filter aborts its request, late results are ignored and permissions errors are shown", async () => {
  const source = readFileSync(require.resolve("../components/TeamComparison.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const evaluate = compileFunction(outputText, ["require", "exports"]);
  const exports = {}, state = [], refs = [], calls = [];
  let index, refIndex;
  let revalidations = 0;
  evaluate((id) => {
    if (id === "react") return {
      useRef: (initial) => refs[refIndex++] ??= { current: initial },
      useEffect: () => {},
      useState: (initial) => {
        const slot = index++;
        if (!(slot in state)) state[slot] = initial;
        return [state[slot], (value) => { state[slot] = typeof value === "function" ? value(state[slot]) : value; }];
      },
    };
    if (id === "lucide-react") return { GitCompareArrows: "i" };
    if (id === "@/lib/team-comparison") return comparisons;
    if (id === "@/lib/RegionalContext") return { useRegionalFormats: () => ({ locale: "en" }) };
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang: "en", t: (key) => key }) };
    if (id === "@/lib/api") return {
      compareTeam: (team, query, signal) => new Promise((resolve, reject) => calls.push({ team, query, signal, resolve, reject })),
    };
    return require(id);
  }, exports);
  const render = () => {
    index = 0;
    refIndex = 0;
    return exports.TeamComparison({ teamId: 1, analytics, analyticsFailed: false, retryAnalytics() {}, revalidateAccess() { revalidations++; }, isCurrent: () => true });
  };
  function nodes(node) {
    return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
  }
  const change = (position, value) => nodes(render()).filter((node) => node.type === "select")[position].props.onChange({ target: { value } });
  const submit = () => nodes(render()).find((node) => node.type === "form").props.onSubmit({ preventDefault() {} });
  change(2, "7");
  change(3, "8");
  submit();
  assert.deepEqual(calls[0].query, { kind: "players", left: 7, right: 8, days: 30 });
  change(1, "90");
  assert.equal(calls[0].signal.aborted, true);
  submit();
  assert.equal(calls[1].query.days, 90);
  calls[0].resolve({ ignored: true });
  calls[1].reject(Object.assign(new Error("permission denied"), { status: 404 }));
  await flush();
  const result = nodes(render());
  assert.ok(result.some((node) => node.props.role === "alert" && node.props.children === "cmp.forbidden"));
  assert.ok(!result.some((node) => "data" in node.props));
  assert.equal(revalidations, 1);
});

test("comparison validates response identity and labels duplicate names with their IDs", () => {
  const rows = [{ id: 4, name: "Match" }, { id: 7, name: "Match" }, { id: 6, name: "Other" }];
  assert.deepEqual(comparisons.withDistinctLabels(rows, (row) => row.id, (row) => row.name)
    .map(({ label }) => label), ["Match · #4", "Match · #7", "Other"]);
  const query = { kind: "teams", right: 7, days: 7 };
  const data = { kind: "teams", days: 7, left: rows[0], right: rows[1], start: "2026-12-01T00:00:00Z", end: "2026-12-08T00:00:00Z" };
  assert.equal(comparisons.validComparison(data, 4, query), true);
  assert.equal(comparisons.validComparison(data, 6, query), false);
  assert.equal(comparisons.validComparison(data, 4, { ...query, right: 6 }), false);
  assert.equal(comparisons.validComparison(data, 4, { ...query, days: 90 }), false);
  assert.equal(comparisons.validComparison({ ...data, end: data.start }, 4, query), false);
});

test("team revalidation preserves an invite draft and clears the coach dashboard on denial", async () => {
  const source = readFileSync(require.resolve("../app/(app)/teams/[id]/page.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const evaluate = compileFunction(outputText + "\nexports.TeamSession = TeamSession;", ["require", "exports"]);
  const exports = {}, state = [], refs = [];
  let index, refIndex, effects;
  let myRole = "owner", foregroundRevision = 0;
  const requests = [];
  evaluate((id) => {
    if (id === "react") return {
      useRef: (initial) => refs[refIndex++] ??= { current: initial },
      useEffect: (fn) => effects.push(fn),
      useState: (initial) => {
        const slot = index++;
        if (!(slot in state)) state[slot] = initial;
        return [state[slot], (value) => { state[slot] = typeof value === "function" ? value(state[slot]) : value; }];
      },
    };
    if (id === "next/navigation") return { useRouter: () => ({}) };
    if (id === "@/components/TeamComparison") return { TeamComparison: "comparison" };
    if (id === "@/lib/friend-session") return {};
    if (id === "@/lib/team-comparison") return comparisons;
    if (id === "@/lib/i18n") return { useT: () => (key) => key };
    if (id === "@/lib/api") return {
      getTeam: async () => {
        requests.push("team");
        return { id: 1, name: "Team", tag: "", my_role: myRole, my_user_id: 7, roster: [] };
      },
      getTeamAnalytics: async () => { requests.push("analytics"); return analytics; },
    };
    return require(id);
  }, exports);
  const render = () => {
    index = 0;
    refIndex = 0;
    effects = [];
    return exports.TeamSession({ id: "1", foregroundRevision, isCurrent: () => true });
  };
  function nodes(node) {
    return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
  }
  render();
  const firstCleanup = effects[0]();
  await flush();
  const original = nodes(render());
  original.find((node) => node.type === "input" && node.props.value === "").props.onChange({ target: { value: "draft-name" } });
  original.find((node) => node.props["aria-label"] === "tm.roleLabel").props.onChange({ target: { value: "coach" } });
  foregroundRevision++;
  const reloading = nodes(render());
  assert.ok(!reloading.some((node) => node.type === "comparison" || node.props.id === "coach"));
  firstCleanup();
  const cleanup = effects[0]();
  await flush();
  const privileged = nodes(render());
  assert.ok(privileged.some((node) => node.type === "input" && node.props.value === "draft-name"));
  assert.ok(privileged.some((node) => node.props["aria-label"] === "tm.roleLabel" && node.props.value === "coach"));
  const compare = privileged.find((node) => node.type === "comparison");
  assert.ok(compare);
  assert.ok(privileged.some((node) => node.props.id === "coach"));
  myRole = "member";
  compare.props.revalidateAccess();
  const pending = nodes(render());
  assert.ok(!pending.some((node) => node.type === "comparison" || node.props.id === "coach"));

  cleanup();
  effects[0]();
  await flush();
  assert.ok(!nodes(render()).some((node) => node.type === "comparison" || node.props.id === "coach"));
  assert.deepEqual(requests, ["team", "analytics", "team", "analytics", "team"]);
});
