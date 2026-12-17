import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { compileFunction } from "node:vm";
import ts from "typescript";
import * as chatState from "./chatState.ts";
import { regionalFormats } from "./regional.ts";
import { translate } from "./i18n.ts";

const require = createRequire(import.meta.url);
const { outputText } = ts.transpileModule(readFileSync(new URL("./match/MatchExplanation.tsx", import.meta.url), "utf8"), {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});

type Rendered = {
  type: unknown;
  props: { accessibilityRole?: string; children?: unknown; disabled?: boolean; onPress?: () => void; title?: string };
};

function isRendered(value: unknown): value is Rendered {
  return typeof value === "object" && value !== null && "props" in value;
}

function nodes(value: unknown): Rendered[] {
  if (Array.isArray(value)) return value.flatMap(nodes);
  return isRendered(value) ? [value, ...nodes(value.props.children)] : [];
}

function harness(token: string | null = "current-token") {
  const state: unknown[] = [];
  const writes: unknown[] = [];
  const calls: { url: string; data: unknown; method: string; signal: AbortSignal }[] = [];
  const pending: ((value: unknown) => void)[] = [];
  let cleanup: (() => void) | undefined;
  let cursor = 0;
  const api = {
    token,
    isCurrentToken(current: string, signal?: AbortSignal) {
      return current === this.token && !signal?.aborted;
    },
    call(url: string, data: unknown, method: string, signal: AbortSignal) {
      calls.push({ url, data, method, signal });
      return new Promise((resolve) => pending.push(resolve));
    },
  };

  const t = translate("de");
  const exports: { MatchExplanation?: (props: { id: number }) => unknown } = {};
  compileFunction(outputText, ["require", "exports"])((id: string) => {
    if (id === "react") return {
      useState(initial: unknown) {
        const index = cursor++;
        if (!(index in state)) state[index] = typeof initial === "function" ? initial() : initial;
        return [state[index], (value: unknown) => { state[index] = value; writes.push(value); }];
      },
      useEffect(effect: () => () => void) {
        cleanup ??= effect();
      },
    };
    if (id === "react-native") return { Text: "Text", View: "View" };
    if (id === "../chatState") return chatState;
    if (id === "../ui") return { Button: "Button", c: {}, s: {}, useApp: () => ({ api, t, lang: "de", regional: regionalFormats("de", {}) }) };
    return require(id);
  }, exports);

  const render = () => {
    cursor = 0;
    return nodes(exports.MatchExplanation?.({ id: 37 }));
  };

  return {
    api, calls, writes, pending, render, t,
    unmount: () => cleanup?.(),
    button: () => {
      const button = render().find((node) => node.type === "Button");
      assert.ok(button?.props.onPress);
      return button.props;
    },
  };
}

const answer = { text: "Setze deine Blendgranaten gezielt ein.", ungrounded: ["88,7"], spent_usd: 0.002055, budget_usd: 1 };
const settle = () => new Promise<void>((resolve) => setImmediate(resolve));

test("match explanations start with a manual tap and only submit once while pending", async () => {
  const view = harness();
  const button = view.button();
  assert.equal(button.title, view.t("explain"));
  assert.equal(view.calls.length, 0);
  button.onPress?.();
  button.onPress?.();
  assert.equal(view.calls.length, 1);
  assert.deepEqual(view.calls[0], {
    url: "/ai/matches/37/explain", data: { lang: "de" }, method: "POST", signal: view.calls[0].signal,
  });
  assert.equal(view.button().disabled, true);
  assert.equal(view.button().title, view.t("thinking"));

  view.pending[0](answer);
  await settle();
  const texts = view.render().filter((node) => node.type === "Text");
  assert.ok(texts.some((node) => node.props.children === answer.text));
  assert.equal(texts.find((node) => node.props.accessibilityRole === "alert")?.props.children,
    "Zahlen ohne Belege: 88,7");
  assert.ok(texts.some((node) => node.props.children === "KI-Nutzung (USD) · $0,002 / $1,00"));
});

test("an unmounted explanation aborts its call and ignores a late response", async () => {
  const view = harness();
  view.button().onPress?.();
  const writes = view.writes.length;
  view.unmount();
  assert.equal(view.calls[0].signal.aborted, true);
  view.pending[0](answer);
  await settle();
  assert.equal(view.writes.length, writes);
});

test("a response sent under a previous token is ignored and a retry requires another tap", async () => {
  const view = harness();
  view.button().onPress?.();
  view.api.token = "replacement-token";
  view.pending[0](answer);
  await settle();
  assert.equal(view.button().title, view.t("explain"));
  assert.equal(view.button().disabled, false);
  assert.equal(view.calls.length, 1);
  view.button().onPress?.();
  assert.equal(view.calls.length, 2);
  view.unmount();
});

test("a signed-out user cannot submit an explanation", () => {
  const view = harness(null);
  const button = view.button();
  assert.equal(button.disabled, true);
  button.onPress?.();
  assert.equal(view.calls.length, 0);
});
