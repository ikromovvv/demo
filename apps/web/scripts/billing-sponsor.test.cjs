const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flush } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const { billingSponsor } = require("../lib/billingSponsor.ts");

const languages = ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"];
const name = "Demo sponsor";
const message = "<img src='https://example.test'> " + "x".repeat(150);
const free = { plan: "free", subscription: null, provider: null, history: [], plans: { free: {}, pro: {} },
  sponsor: { name, messages: { uz: message } } };
const pro = { ...free, plan: "pro", sponsor: undefined };

test("sponsor needs a confirmed Free plan, no active period and current-language text", () => {
  assert.equal(billingSponsor(pro, "uz"), null);
  assert.equal(billingSponsor({ ...pro, sponsor: free.sponsor }, "uz"), null);
  assert.equal(billingSponsor({ ...free, subscription: { active: true } }, "uz"), null);
  assert.equal(billingSponsor({ ...free, subscription: undefined }, "uz"), null);
  assert.equal(billingSponsor(free, "en"), null);
  assert.equal(billingSponsor({ ...free, sponsor: undefined }, "uz"), null);
  const disclosures = languages.map((lang) => {
    const sponsor = { name, messages: { [lang]: message } };
    const result = billingSponsor({ ...free, sponsor }, lang);
    assert.deepEqual([result.name, result.message], [name, message]);
    return result.disclosure;
  });
  assert.equal(new Set(disclosures).size, languages.length);
});

const source = readFileSync(require.resolve("../app/(app)/pro/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const evaluate = compileFunction(outputText, ["require", "exports"]);

function deferred() {
  let resolve, reject;
  const promise = new Promise((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}

function view() {
  const states = [], refs = [], reads = [], writes = [];
  let epoch = 0, token = "a", stateIndex, refIndex, effect;
  const exports = {};
  evaluate((id) => {
    if (id === "react") return {
      useState: (initial) => {
        const i = stateIndex++;
        if (!(i in states)) states[i] = initial;
        return [states[i], (value) => { states[i] = typeof value === "function" ? value(states[i]) : value; }];
      },
      useRef: (initial) => (refs[refIndex++] ??= { current: initial }),
      useEffect: (fn) => { effect = fn; },
    };
    if (id === "@/lib/api") return {
      getToken: () => token,
      getBilling: (signal) => {
        const request = deferred();
        reads.push({ ...request, signal });
        return request.promise;
      },
      redeemPromo: (code, signal) => {
        const request = deferred();
        writes.push({ ...request, code, signal });
        return request.promise;
      },
    };
    if (id === "@/components/AppShell") return { useAccount: () => ({ sessionEpoch: epoch }) };
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang: "uz", t: (key, params) => key === "pro.operatorQueueTier" ? `operator queue · ${params.tier}` : key }) };
    if (id === "@/lib/RegionalContext") return { useRegionalFormats: () => ({ number: (value, options) => new Intl.NumberFormat("en", options).format(value), date: String }) };
    if (id === "@/lib/billingSponsor") return { billingSponsor };
    return require(id);
  }, exports);
  return {
    render() {
      stateIndex = 0;
      refIndex = 0;
      return exports.default().type();
    },
    mount() { return effect(); },
    pageKey() { return exports.default().key; },
    switchToken() { token = "b"; epoch++; },
    reads,
    writes,
  };
}

function find(node, type) {
  if (!isValidElement(node)) return undefined;
  if (node.type === type) return node;
  return Children.toArray(node.props.children).map((child) => find(child, type)).find(Boolean);
}

test("one wrapping text aside follows history and disappears before a promo write", async () => {
  const page = view();
  page.render();
  const cleanup = page.mount();
  const read = page.reads[0];
  read.resolve(free);
  await flush();
  const tree = page.render();
  const aside = find(tree, "aside");
  assert.equal(tree.props.children.at(-1), find(tree.props.children.at(-1), "aside"));
  assert.equal(tree.props.children.at(-2).props["aria-labelledby"], "hist");
  assert.equal(find(tree, "form").props.children.length, 2);
  assert.equal(find(aside, "a"), undefined);
  assert.equal(find(aside, "img"), undefined);
  assert.match(aside.props.className, /\[overflow-wrap:anywhere\]/);
  assert.equal(aside.props.children[2].props.children, message);
  find(tree, "input").props.onChange({ target: { value: "promo" } });
  find(page.render(), "form").props.onSubmit({ preventDefault() {} });
  assert.equal(read.signal.aborted, true);
  assert.equal(find(page.render(), "aside"), undefined);
  assert.equal(page.writes[0].code, "promo");
  page.writes[0].resolve(pro);
  await flush();
  assert.equal(find(page.render(), "aside"), undefined);
  assert.equal(page.reads.length, 1);
  cleanup();
});

test("account epoch remounts billing and stale reads cannot publish for switched tokens", async () => {
  const page = view();
  page.render();
  const cleanup = page.mount();
  assert.equal(page.pageKey(), "0");
  page.switchToken();
  assert.equal(page.pageKey(), "1");
  page.reads[0].resolve({ ...free, operator_queue_tier: "team" });
  await flush();
  assert.equal(find(page.render(), "aside"), undefined);
  assert.equal(find(page.render(), "h2"), undefined);
  cleanup();
  assert.equal(page.reads[0].signal.aborted, true);
});

test("unmount aborts a pending promo and its late billing response stays hidden", async () => {
  const page = view();
  page.render();
  const cleanup = page.mount();
  page.reads[0].resolve(free);
  await flush();
  find(page.render(), "input").props.onChange({ target: { value: "promo" } });
  find(page.render(), "form").props.onSubmit({ preventDefault() {} });
  const write = page.writes[0];
  cleanup();
  assert.equal(write.signal.aborted, true);
  write.resolve(free);
  await flush();
  assert.equal(find(page.render(), "aside"), undefined);
});

test("billing failure allows a retry without displaying stale copy", async () => {
  const page = view();
  page.render();
  const cleanup = page.mount();
  page.reads[0].reject(new Error("offline"));
  await flush();
  const tree = page.render();
  assert.equal(find(tree, "aside"), undefined);
  const retry = find(tree, "button");
  assert.equal(retry.props.children, "dash.retry");
  retry.props.onClick();
  cleanup();
  page.render();
  const end = page.mount();
  page.reads[1].resolve(free);
  await flush();
  assert.ok(find(page.render(), "aside"));
  end();
});

test("billing history hides legacy notes and never invents a day change for refunds", async () => {
  const page = view();
  page.render();
  const cleanup = page.mount();
  const history = ["payment", "refund", "admin", "promo", "private-kind"].map((kind, id) => ({
    id, kind, days: [30, 0, 1, 5, 0][id], note: "internal-note", created_at: "2026-01-01",
  }));
  page.reads[0].resolve({ ...pro, history });
  await flush();
  const rows = find(page.render(), "ul").props.children;
  assert.deepEqual(rows.map((row) => row.props.children[0].props.children),
    ["pro.payment", "pro.refund", "pro.adminGrant", "pro.promo", "pro.planChange"]);
  const delta = (index) => rows[index].props.children[1].props.children[0];
  assert.equal(delta(0).props.children[0], "+30 days");
  assert.equal(delta(1), null);
  assert.equal(delta(2).props.children[0], "+1 day");
  assert.equal(delta(4), null);
  cleanup();
});

function currentPlan(tree) {
  return Children.toArray(tree.props.children).find((node) => node.props["aria-labelledby"] === "cur");
}

function queueTierLabel(tree) {
  return Children.toArray(currentPlan(tree).props.children)
    .find((node) => typeof node.props.children === "string" && node.props.children.startsWith("operator queue · "));
}

test("the operator queue tier is shown alongside a separate personal plan", async () => {
  for (const [billing, expected] of [
    [{ ...free, operator_queue_tier: "team" }, "pro.queueTeam"],
    [{ ...pro, operator_queue_tier: "team" }, "pro.queueTeam"],
    [{ ...pro, operator_queue_tier: "pro" }, "Pro"],
    [{ ...free, operator_queue_tier: "free" }, "pro.free"],
    [{ ...free, operator_queue_tier: null }, null],
    [{ ...free, operator_queue_tier: "future" }, null],
    [free, null],
  ]) {
    const page = view();
    page.render();
    const cleanup = page.mount();
    page.reads[0].resolve(billing);
    await flush();
    const tree = page.render();
    assert.equal(find(currentPlan(tree), "h2").props.children.at(-1), billing.plan === "pro" ? "Pro" : "pro.free");
    assert.equal(queueTierLabel(tree)?.props.children ?? null, expected === null ? null : `operator queue · ${expected}`);
    cleanup();
  }
});

test("promo and a subsequent billing reload each use the server's current queue tier", async () => {
  const page = view();
  page.render();
  const cleanup = page.mount();
  page.reads[0].resolve({ ...free, operator_queue_tier: "team" });
  await flush();
  find(page.render(), "input").props.onChange({ target: { value: "promo" } });
  find(page.render(), "form").props.onSubmit({ preventDefault() {} });
  page.writes[0].resolve({ ...pro, operator_queue_tier: "team" });
  await flush();
  assert.equal(find(currentPlan(page.render()), "h2").props.children.at(-1), "Pro");
  assert.equal(queueTierLabel(page.render()).props.children, "operator queue · pro.queueTeam");
  cleanup();

  page.render();
  const end = page.mount();
  page.reads[1].resolve({ ...pro, operator_queue_tier: "pro" });
  await flush();
  assert.equal(queueTierLabel(page.render()).props.children, "operator queue · Pro");
  end();
});
