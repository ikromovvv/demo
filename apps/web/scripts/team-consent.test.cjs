const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");
const { API_URL, answerInvite, setShareStats } = require("../lib/api.ts");

test("team invites disclose the sharing choice before acceptance and associate it with the button", () => {
  const { outputText } = ts.transpileModule(readFileSync(require.resolve("../app/(app)/teams/page.tsx"), "utf8"), {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const exports = {};
  const initialState = [[], [{ id: 11, from: "Owner", team: "Team", role: "member" }]];
  const copy = { "tm.shareNote": "Team stats sharing is off when you join", "tm.accept": "Accept" };
  compileFunction(outputText, ["require", "exports"])((id) => {
    if (id === "next/link") return { default: "a" };
    if (id === "react") return {
      useState: (initial) => [initialState.length ? initialState.shift() : initial, () => {}],
      useCallback: (callback) => callback,
      useEffect: () => {},
    };
    if (id === "@/lib/i18n") return { useT: () => (key) => copy[key] ?? key };
    if (id === "@/lib/api") return { answerInvite };
    return require(id);
  }, exports);
  const html = renderToStaticMarkup(exports.default());
  const notice = html.indexOf('id="team-invite-privacy"');
  const accept = html.indexOf('<button aria-describedby="team-invite-privacy"');
  assert.ok(notice >= 0 && notice < accept);
  assert.match(html, /id="team-invite-privacy"[^>]*>Team stats sharing is off when you join<\/p>/);
  assert.match(html, /aria-describedby="team-invite-privacy"[^>]*>Accept<\/button>/);
});

test("joining sends no consent, and granting or revoking consent uses the membership endpoint", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  await answerInvite(11, true);
  await setShareStats(7, 9, true);
  await setShareStats(7, 9, false);

  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, init] }) => [url, init.method, JSON.parse(init.body)]), [
    [`${API_URL}/auth/teams/invites`, "POST", { id: 11, accept: true }],
    [`${API_URL}/auth/teams/7/members/9`, "PATCH", { share_stats: true }],
    [`${API_URL}/auth/teams/7/members/9`, "PATCH", { share_stats: false }],
  ]);
});

test("owners can grant and revoke consent from their own team page", async (t) => {
  const { outputText } = ts.transpileModule(readFileSync(require.resolve("../app/(app)/teams/[id]/page.tsx"), "utf8"), {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const { Children, isValidElement } = require("react");
  function find(tree, predicate) {
    for (const node of Children.toArray(tree)) {
      if (!isValidElement(node)) continue;
      if (predicate(node)) return node;
      const found = find(node.props.children, predicate);
      if (found) return found;
    }
  }
  const exports = {};
  const team = { id: 7, name: "Fixture", my_role: "owner", my_user_id: 9, my_share_stats: false,
    roster: [{ user_id: 9, name: "Owner", role: "owner", share_stats: false }] };
  const routeState = [{ signedIn: true, isCurrent: () => true, revision: 1 }, 0];
  const screenState = [];
  const ref = { current: false };
  let state = routeState;
  let slot = 0;
  compileFunction(outputText, ["require", "exports"])((id) => {
    if (id === "next/navigation") return { useParams: () => ({ id: "7" }), useRouter: () => ({}) };
    if (id === "react") return {
      useState: (initial) => {
        const index = slot++;
        const current = state;
        if (!(index in current)) current[index] = initial;
        return [current[index], (value) => { current[index] = typeof value === "function" ? value(current[index]) : value; }];
      },
      useEffect: () => {},
      useRef: () => ref,
    };
    if (id === "@/lib/i18n") return { useT: () => (key) => key };
    if (id === "@/lib/api") return { setShareStats };
    if (id === "@/components/TeamComparison") return { TeamComparison: "div" };
    if (id === "@/lib/team-comparison" || id === "@/lib/friend-session") return {};
    return require(id);
  }, exports);
  const route = exports.default();
  function render() {
    state = screenState;
    slot = 0;
    screenState[1] = { revision: `0:${screenState[0] ?? 0}`, team };
    return route.type(route.props);
  }
  const checkbox = () => find(render(), node => node.type === "input" && node.props.type === "checkbox");
  let resolve;
  const fetch = t.mock.method(globalThis, "fetch", () => new Promise((done) => { resolve = done; }));
  let control = checkbox();
  assert.equal(control.props.checked, false);
  assert.equal(find(render(), node => ["tm.remove", "tm.leave"].includes(node.props.children)), undefined);
  control.props.onChange({ target: { checked: true } });
  assert.equal(checkbox().props.disabled, true);
  control.props.onChange({ target: { checked: true } });
  assert.equal(fetch.mock.calls.length, 1);
  team.my_share_stats = true;
  resolve(Response.json({ share_stats: true }));
  await new Promise((done) => setImmediate(done));

  control = checkbox();
  assert.equal(control.props.checked, true);
  assert.equal(control.props.disabled, false);
  control.props.onChange({ target: { checked: false } });
  resolve(Response.json({ detail: "Changes unavailable" }, { status: 503 }));
  await new Promise((done) => setImmediate(done));

  control = checkbox();
  assert.equal(control.props.checked, true);
  assert.equal(control.props.disabled, false);
  assert.ok(find(render(), node => node.props.role === "alert"));
  control.props.onChange({ target: { checked: false } });
  team.my_share_stats = false;
  resolve(Response.json({ share_stats: false }));
  await new Promise((done) => setImmediate(done));
  assert.equal(checkbox().props.checked, false);
  assert.equal(find(render(), node => node.props.role === "alert"), undefined);
  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, init] }) =>
    [url, init.method, JSON.parse(init.body).share_stats]), [
    [`${API_URL}/auth/teams/7/members/9`, "PATCH", true],
    [`${API_URL}/auth/teams/7/members/9`, "PATCH", false],
    [`${API_URL}/auth/teams/7/members/9`, "PATCH", false],
  ]);
});
