const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flushActions } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const { API_URL, editApp, rotateAppSecret } = require("../lib/api.ts");

test("OAuth app edits and rotation use distinct endpoints and payloads", async (t) => {
  const redirect = "https://app.example.com/oauth/callback";
  const app = { id: 3, name: "Team stats", redirect_uris: [redirect] };
  const fetch = t.mock.method(globalThis, "fetch", async (url) =>
    Response.json(url.endsWith("/rotate-secret") ? { ...app, client_secret: "dls_test" } : app),
  );

  assert.deepEqual(await editApp(3, "Team stats", [redirect]), app);
  assert.deepEqual(await rotateAppSecret(3), { ...app, client_secret: "dls_test" });
  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, options] }) => [
    url, options.method, JSON.parse(options.body),
  ]), [
    [`${API_URL}/auth/apps/3`, "PATCH", { name: "Team stats", redirect_uris: [redirect] }],
    [`${API_URL}/auth/apps/3/rotate-secret`, "POST", {}],
  ]);
});

test("The settings screen clears a previous secret for public registration and failed rotation", async () => {
  const app = {
    id: 3, name: "Team stats", client_id: "dlc_existing", redirect_uris: ["https://app.example.com/cb"],
    confidential: true, disabled: false,
  };
  const previous = { ...app, client_secret: "dls_previous" };
  const publicApp = { ...app, id: 4, client_id: "dlc_public", confidential: false, client_secret: null };
  const source = readFileSync(require.resolve("../components/AppsSection.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const evaluate = compileFunction(outputText, ["require", "exports", "window"]);
  const exports = {};
  const state = [[app], "Public app", publicApp.redirect_uris[0], false, null, false, previous, ""];
  let hook = 0;
  evaluate((id) => {
    if (id === "react") return {
      useState: () => {
        const index = hook++;
        return [state[index], (value) => { state[index] = value; }];
      },
      useEffect: () => {},
    };
    if (id === "@/lib/i18n") return { useI18n: () => ({ t: (key) => key }) };
    if (id === "@/lib/api") return {
      createApp: async () => publicApp,
      rotateAppSecret: async () => { throw new Error("Rotation failed"); },
    };
    return require(id);
  }, exports, { confirm: () => true });

  function find(predicate) {
    hook = 0;
    const pending = [exports.DeveloperApps()];
    while (pending.length) {
      const node = pending.shift();
      if (isValidElement(node)) {
        if (predicate(node)) return node;
        pending.push(...Children.toArray(node.props.children));
      }
    }
  }

  assert.ok(Children.toArray(find((el) => el.props.role === "status").props.children)
    .some((el) => el.props.children === app.client_id));
  find((el) => el.type === "form").props.onSubmit({ preventDefault: () => {} });
  await flushActions();
  assert.equal(find((el) => el.props.role === "status"), undefined);
  assert.ok(find((el) => el.type === "code" && el.props.children === publicApp.client_id));

  state[6] = previous;
  find((el) => el.type === "button" && el.props.children === "ap.rotate").props.onClick();
  await flushActions();
  assert.equal(find((el) => el.props.role === "status"), undefined);
  assert.equal(find((el) => el.props.role === "alert").props.children, "Rotation failed");
});
