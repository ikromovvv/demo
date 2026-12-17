const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flush } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const { API_URL, loginExchange } = require("../lib/api.ts");
const helpers = require("../lib/provider-callback.ts");

test("one-time sign-in sends OTP or recovery code only when supplied", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ token: "test-token", user: { id: 1 } }));
  await loginExchange("temporary");
  await loginExchange("temporary", "recovery-code");
  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, options] }) => [url, options.method, JSON.parse(options.body)]), [
    [`${API_URL}/auth/exchange`, "POST", { code: "temporary" }],
    [`${API_URL}/auth/exchange`, "POST", { code: "temporary", otp: "recovery-code" }],
  ]);
});

test("post-login redirect rejects off-site, browser-normalized and encoded separators", () => {
  for (const path of [null, "", "https://foreign.test", "//foreign.test", "/\\foreign.test", "/\n/foreign.test", "/foo/..//foreign.test", "/%2Fforeign.test", "/%255cforeign.test"]) {
    assert.equal(helpers.safeCallbackNext(path), "/matches", path);
  }
  assert.equal(helpers.safeCallbackNext("/settings#auth"), "/settings#auth");
  assert.equal(helpers.safeCallbackNext("/oauth/authorize?redirect_uri=https%3A%2F%2Fclient.test%2Fcb"), "/oauth/authorize?redirect_uri=https%3A%2F%2Fclient.test%2Fcb");
});

const source = readFileSync(require.resolve("../app/auth/callback/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const evaluate = compileFunction(outputText, ["require", "exports", "window", "FormData"]);

function callbackView(search, exchange, save = () => {}) {
  const history = [];
  const tokens = [];
  const routes = [];
  const calls = [];
  const states = [];
  const refs = [];
  let state = 0, ref = 0, effect;
  const router = { replace: (route) => routes.push(route) };
  const exports = {};
  evaluate((id) => {
    if (id === "react") return {
      useRef: (initial) => { const index = ref++; return refs[index] ??= { current: initial }; },
      useState: (initial) => {
        const index = state++;
        if (!(index in states)) states[index] = initial;
        return [states[index], (value) => { states[index] = value; }];
      },
      useCallback: (fn) => fn,
      useEffect: (fn) => { effect = fn; },
    };
    if (id === "next/navigation") return { useRouter: () => router };
    if (id === "next/link") return { default: "a" };
    if (id === "lucide-react") return { Loader2: "i", XCircle: "i" };
    if (id === "@/components/Logo") return { Logo: "i" };
    if (id === "@/lib/i18n") return { useT: () => (key) => key, LangSwitch: "div" };
    if (id === "@/lib/provider-callback") return helpers;
    if (id === "@/lib/api") return {
      loginExchange: async (...args) => { calls.push(args); return exchange(...args); },
      setToken: (value) => { save(value); tokens.push(value); },
    };
    return require(id);
  }, exports, {
    location: { search, pathname: "/auth/callback" },
    history: { state: { counter: 1 }, replaceState: (...args) => history.push(args) },
  }, class FakeFormData { constructor(form) { this.form = form; } get(key) { return this.form[key]; } });
  const render = () => { state = 0; ref = 0; return exports.default(); };
  function find(tree, predicate) {
    if (!isValidElement(tree)) return undefined;
    if (predicate(tree)) return tree;
    for (const child of Children.toArray(tree.props.children)) {
      const match = find(child, predicate);
      if (match) return match;
    }
  }
  render();
  const cleanup = effect();
  cleanup();
  effect();
  return { render, find, history, tokens, routes, calls };
}

const oauthError = (code) => Object.assign(new Error("backend"), { status: 400, code });

test("linked-provider callback consumes its URL once and prompts for OTP, supports retry with recovery code", async () => {
  const page = callbackView("?code=live-code&linked=1&next=%2Fsettings", async (_, otp) => {
    if (!otp) throw oauthError("otp_required");
    if (otp !== "recovery-code") throw oauthError("otp_invalid");
    return { token: "session-token" };
  });
  await flush();
  assert.deepEqual(page.history, [[{ counter: 1 }, "", "/auth/callback"]]);
  assert.deepEqual(page.calls, [["live-code", undefined]]);
  assert.deepEqual(page.tokens, []);
  const form = page.find(page.render(), (node) => node.type === "form");
  assert.ok(form);
  const submit = (otp) => form.props.onSubmit({ currentTarget: { otp }, preventDefault() {} });
  submit("000000");
  submit("recovery-code");
  await flush();
  assert.equal(page.calls.length, 2, "double submit does not redeem while a request is pending");
  assert.ok(page.find(page.render(), (node) => node.props.role === "alert" && node.props.children === "cb.otpInvalid"));
  submit(" recovery-code ");
  await flush();
  assert.deepEqual(page.calls.at(-1), ["live-code", "recovery-code"]);
  assert.deepEqual(page.tokens, ["session-token"]);
  assert.deepEqual(page.routes, ["/settings"]);
});

test("expired and locked callbacks show restart without automatically replaying a code", async () => {
  for (const [code, message] of [[undefined, "cb.expired"], ["otp_locked", "cb.otpLocked"]]) {
    const page = callbackView("?code=obsolete", async () => { throw oauthError(code); });
    await flush();
    const alert = page.find(page.render(), (node) => node.props.role === "alert");
    assert.equal(alert.props.children, message);
    assert.equal(page.find(page.render(), (node) => node.type === "form"), undefined);
    assert.equal(page.calls.length, 1);
    assert.deepEqual(page.tokens, []);
  }
});

test("transient exchange failures expose a manual retry and missing codes expose sign-in restart", async () => {
  let first = true;
  const retry = callbackView("?code=temporary", async () => {
    if (first) { first = false; throw new TypeError("Failed to fetch"); }
    return { token: "session-token" };
  });
  await flush();
  const button = retry.find(retry.render(), (node) => node.type === "button");
  assert.ok(button);
  assert.equal(retry.calls.length, 1);
  button.props.onClick();
  await flush();
  assert.deepEqual(retry.tokens, ["session-token"]);

  const missing = callbackView("", async () => { throw new Error("unexpected exchange"); });
  assert.equal(missing.find(missing.render(), (node) => node.props.role === "alert").props.children, "cb.expired");
  assert.deepEqual(missing.calls, []);
});

test("a malformed success or storage failure requires a fresh sign-in", async () => {
  const malformed = callbackView("?code=temporary", async () => ({ token: " " }));
  const blocked = callbackView("?code=temporary", async () => ({ token: "valid" }), () => { throw new Error("storage blocked"); });
  for (const page of [malformed, blocked]) {
    await flush();
    assert.equal(page.find(page.render(), (node) => node.props.role === "alert").props.children, "cb.exchangeRestart");
    assert.ok(page.find(page.render(), (node) => node.props.href === "/login"));
    assert.deepEqual(page.tokens, []);
    assert.deepEqual(page.routes, []);
    assert.equal(page.calls.length, 1);
  }
});
