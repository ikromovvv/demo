const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

const source = readFileSync(require.resolve("../app/(app)/reels/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(source + "\nexport { Player };", {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});

function fixture() {
  const lib = {};
  let token = "first";
  let effect;
  let resolve;
  const requests = [], created = [], revoked = [];
  compileFunction(outputText, ["require", "exports", "fetch", "URL"])(name => {
    if (name === "react") return { ...require("react"), useEffect: callback => { effect = callback; } };
    if (name === "next/link") return { default: "a" };
    if (name === "@/lib/api") return { API_URL: "/api/v1", getToken: () => token };
    if (name === "@/lib/i18n") return { useI18n: () => ({ t: key => key, lang: "en" }) };
    if (name === "@/lib/data") return { mapLabel: map => map };
    if (name === "@/lib/player-navigation") return { playerProfilePath: () => null };
    if (name === "@/components/AppShell") return {};
    if (name === "@/lib/RegionalContext") return { useRegionalFormats: () => ({ number: String }) };
    return require(name);
  }, lib, (path, options) => {
    requests.push({ path, options });
    return new Promise(done => { resolve = done; });
  }, {
    createObjectURL(blob) { created.push(blob); return "blob:test"; },
    revokeObjectURL(url) { revoked.push(url); },
  });
  return {
    requests, created, revoked, start: () => effect(),
    switchAccount() { token = "second"; },
    async finish() {
      resolve({ ok: true, blob: async () => "fixture video" });
      await new Promise(done => setImmediate(done));
    },
    render(item, audiences = []) {
      return renderToStaticMarkup(createElement(lib.Player, {
        token, item: { author: "test", kind: "montage", map: "de_test", ...item }, audiences,
      }));
    },
  };
}

test("private previews require owner access and publishing is explicit", async () => {
  const f = fixture(), clip = { mine: true, clip: 5, version: "fixture" };
  assert.match(f.render(clip), /settings#privacy/);
  const page = f.render(clip, ["friends"]);
  assert.match(page, /<input(?=[^>]*required)(?=[^>]*type="checkbox")/);
  assert.doesNotMatch(page, /checked|mp.share/);
  const close = f.start();
  const [{ path, options }] = f.requests;
  assert.equal(path, "/api/v1/reels/clips/5/video?version=fixture");
  assert.equal(options.headers.Authorization, "Token first");
  await f.finish();
  assert.deepEqual(f.created, ["fixture video"]);
  close();
  assert.equal(options.signal.aborted, true);
  assert.deepEqual(f.revoked, ["blob:test"]);
});

test("cross-account playback drops a late blob and never gives visitors publishing controls", async () => {
  const f = fixture();
  const page = f.render({ mine: false, id: "post" }, ["friends", "public"]);
  assert.doesNotMatch(page, /checkbox|Publish|Withdraw/);
  const close = f.start();
  assert.equal(f.requests[0].path, "/api/v1/reels/post/video");
  f.switchAccount();
  await f.finish();
  assert.deepEqual(f.created, []);
  close();
});
