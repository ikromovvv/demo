const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const ts = require("typescript");
const { regionalFormats, regionalPreferences } = require("../lib/regional.ts");
const { fr } = require("../lib/locales/fr.ts");
const { de } = require("../lib/locales/de.ts");

const source = readFileSync(require.resolve("../components/CoachPanel.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
});
const loadPanel = compileFunction(outputText, ["require", "exports"]);
const settle = () => new Promise((resolve) => setImmediate(resolve));

function nodes(node) {
  if (Array.isArray(node)) return node.flatMap(nodes);
  if (!node?.props) return [];
  return [node, ...nodes(node.props.children)];
}

function renderedText(node) {
  if (Array.isArray(node)) return node.map(renderedText).join("");
  if (typeof node === "string") return node;
  return renderedText(node?.props?.children ?? "");
}

function harness() {
  let language = "en";
  let frame;
  const calls = [];
  const exports = {};
  function request(kind, args) {
    return new Promise((resolve) => calls.push({ kind, args, resolve }));
  }
  const hooks = {
    useState(initial) {
      const { values } = frame;
      const index = frame.cursor++;
      if (!(index in values)) values[index] = initial;
      return [values[index], (value) => { values[index] = value; }];
    },
    useRef(initial) {
      const index = frame.cursor++;
      return frame.values[index] ??= { current: initial };
    },
    useEffect(effect, dependencies) {
      const owner = frame;
      const index = owner.cursor++;
      const previous = owner.values[index];
      if (previous && dependencies.every((value, i) => Object.is(value, previous.dependencies[i]))) return;
      owner.effects.push(() => {
        previous?.cleanup?.();
        owner.values[index] = { dependencies, cleanup: effect() };
      });
    },
  };
  loadPanel((id) => {
    if (id === "react") return hooks;
    if (id === "@/lib/i18n") return {
      useI18n: () => ({ lang: language }),
      useT: () => (key, values = {}) => {
        const label = { de, fr }[language]?.[key] ?? key;
        return label.replace(/\{(\w+)\}/g, (placeholder, name) => values[name] ?? placeholder);
      },
    };
    if (id === "@/lib/RegionalContext") return {
      useRegionalFormats: () => regionalFormats(language, regionalPreferences(), "UTC"),
    };
    if (id === "@/lib/roundCoach") return {};
    if (id === "./AppShell") return { useAccount: () => ({ sessionEpoch: 0 }) };
    if (id === "@/lib/api") return {
      chatCoach: (...args) => request("chat", args),
      explainMatch: (...args) => request("explain", args),
      getMatchCoach: async () => ({ findings: [{ id: "adr_good" }], has_utility: true }),
    };
    return require(id);
  }, exports);

  return {
    exports, calls,
    setLanguage: (next) => { language = next; },
    mount(component, props = {}) {
      const owner = { values: [], effects: [], cursor: 0 };
      return {
        render: () => {
          owner.cursor = 0;
          frame = owner;
          const result = nodes(component(props));
          frame = undefined;
          for (const effect of owner.effects.splice(0)) effect();
          return result;
        },
        unmount: () => owner.values.forEach((value) => value?.cleanup?.()),
      };
    },
  };
}

const select = (tree, type) => {
  const node = tree.find((item) => item.type === type);
  assert.ok(node, `Expected ${typeof type === "function" ? type.name : type}`);
  return node;
};

test("match explanations stay manual and a language change aborts the old explanation", async () => {
  const ui = harness();
  const parent = ui.mount(ui.exports.MatchCoachPanel, { matchId: "37" });
  const contentElement = parent.render()[0];
  const content = ui.mount(contentElement.type, contentElement.props);
  content.render();
  await settle();

  const oldElement = select(content.render(), ui.exports.AiNote);
  assert.equal(oldElement.key, "en");
  const oldNote = ui.mount(oldElement.type, oldElement.props);
  const button = select(oldNote.render(), "button");
  assert.equal(button.props.children, "ai.explain");
  assert.equal(ui.calls.length, 0);
  const pending = button.props.onClick();
  await button.props.onClick();
  assert.equal(ui.calls.length, 1);
  assert.equal(ui.calls[0].kind, "explain");
  assert.deepEqual(ui.calls[0].args.slice(0, 2), ["37", "en"]);
  assert.equal(select(oldNote.render(), "button").props.disabled, true);

  ui.setLanguage("fr");
  const newElement = select(content.render(), ui.exports.AiNote);
  assert.equal(newElement.key, "fr");
  oldNote.unmount();
  assert.equal(ui.calls[0].args[2].aborted, true);
  const newNote = ui.mount(newElement.type, newElement.props);
  newNote.render();
  ui.calls[0].resolve({ text: "Old response", spent_usd: 0.004, budget_usd: 1 });
  await pending;
  assert.ok(oldNote.render().every((node) => node.props.children !== "Old response"));
  assert.equal(ui.calls.length, 1);

  const newest = select(newNote.render(), "button").props.onClick();
  assert.deepEqual(ui.calls[1].args.slice(0, 2), ["37", "fr"]);
  ui.calls[1].resolve({ text: "Nouvelle réponse", spent_usd: 0.004, budget_usd: 1 });
  await newest;
  const response = newNote.render();
  assert.ok(response.some((node) => node.props.children === "Nouvelle réponse"));
  assert.match(renderedText(response[0]), /Ce mois-ci : 0,004 \$ sur 1,00 \$/);
  newNote.unmount();
  content.unmount();
});

test("chat restores the draft after a language change without retransmitting it", async () => {
  const ui = harness();
  const chat = ui.mount(ui.exports.CoachChat);
  const draft = "How can I improve my utility?";
  const event = { preventDefault() {} };
  select(chat.render(), "input").props.onChange({ target: { value: draft } });
  const form = select(chat.render(), "form");
  form.props.onSubmit(event);
  form.props.onSubmit(event);
  assert.equal(ui.calls.length, 1);
  assert.equal(ui.calls[0].kind, "chat");
  assert.deepEqual(ui.calls[0].args.slice(0, 3), [draft, [], "en"]);
  assert.equal(select(chat.render(), "input").props.readOnly, true);

  ui.setLanguage("de");
  chat.render();
  assert.equal(ui.calls[0].args[3].aborted, true);
  assert.equal(select(chat.render(), "input").props.value, draft);
  assert.equal(select(chat.render(), "input").props.readOnly, false);
  ui.calls[0].args[4](123);
  ui.calls[0].resolve({ reply: "Old response", spent_usd: 0.004, budget_usd: 1 });
  await settle();
  assert.equal(ui.calls.length, 1);
  assert.equal(select(chat.render(), "input").props.value, draft);
  assert.ok(chat.render().every((node) => node.props.children !== "Old response"));

  select(chat.render(), "form").props.onSubmit(event);
  assert.equal(ui.calls.length, 2);
  assert.deepEqual(ui.calls[1].args.slice(0, 3), [draft, [], "de"]);
  ui.calls[1].resolve({ reply: "Übe mit einem Teamkollegen.", spent_usd: 0.008, budget_usd: 1 });
  await settle();
  const response = chat.render();
  assert.ok(response.some((node) => node.type === "li" && node.props.children.includes("Übe mit einem Teamkollegen.")));
  assert.match(renderedText(response[0]), /Diesen Monat \$0,008 von \$1,00/);
  chat.unmount();
});
