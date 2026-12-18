import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { compileFunction } from "node:vm";
import { Children, isValidElement, type ReactElement, type ReactNode } from "react";
import { Fragment, jsx } from "react/jsx-runtime";
import ts from "typescript";
import { Api } from "./api.ts";
import { normalizeDeviceCode } from "./devicePanel.ts";
import { translate } from "./i18n.ts";

type Props = { children?: ReactNode; title?: string; disabled?: boolean; onPress?: () => void; onChangeText?: (text: string) => void };
function nodes(tree: ReactNode): ReactElement<Props>[] {
  return Children.toArray(tree).flatMap(node => isValidElement<Props>(node) ? [node, ...nodes(node.props.children)] : []);
}

test("device approval requires the own-computer warning and explicit confirmation", () => {
  const { outputText } = ts.transpileModule(readFileSync(new URL("./account/DevicePanel.tsx", import.meta.url), "utf8"), {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const api = new Api("https://demo.example", "fixture");
  const approved: string[] = [];
  const panel = { refresh() {}, close() {}, approve(code: string) { approved.push(code); } };
  const scope = { api, token: api.token };
  const state: unknown[] = [{ scope, snapshot: { devices: [], approval: "idle" }, panel }, null, null, Date.now()];
  let stateIndex = 0;
  const t = translate("en");
  const imports: Record<string, unknown> = {
    "react/jsx-runtime": { Fragment, jsx, jsxs: jsx },
    react: {
      useCallback: (fn: unknown) => fn, useEffect: () => {}, useLayoutEffect: () => {}, useMemo: () => scope,
      useState: () => {
        const idx = stateIndex++;
        return [state[idx], (next: unknown) => { state[idx] = next; }];
      },
    },
    "react-native": { Text: "Text", View: "View" },
    "../ui": { useApp: () => ({ api, t, regional: {} }), Button: "Button", useScreenRefresh: () => {}, c: {}, s: {} },
    "../kit": { Field: "Field" },
    "../devicePanel": { normalizeDeviceCode, nextDeviceExpiry: () => null },
  };
  const screen: { DevicePanel?: () => ReactNode } = {};
  compileFunction(outputText, ["require", "exports"])((id: string) => {
    assert.ok(id in imports, id);
    return imports[id];
  }, screen);
  const render = () => { stateIndex = 0; return nodes(screen.DevicePanel!()); };
  const button = (title: string) => render().find(node => node.props.title === title)?.props;
  const enter = (value: string) => render().find(node => node.type === "Field")?.props.onChangeText!(value);

  button(t("devApproveStart"))!.onPress!();
  assert.ok(render().some(node => node.props.children === t("devApproveWarning")));
  enter("incorrect");
  assert.equal(button(t("devApproveReview"))!.disabled, true);
  enter("bcdf2345");
  button(t("devApproveReview"))!.onPress!();
  assert.ok(render().some(node => node.props.children === t("devApproveConfirm", { code: "BCDF-2345" })));
  assert.deepEqual(approved, []);
  button(t("cancel"))!.onPress!();
  assert.deepEqual(approved, []);

  button(t("devApproveStart"))!.onPress!();
  enter("bcdf2345");
  button(t("devApproveReview"))!.onPress!();
  button(t("devApproveSubmit"))!.onPress!();
  assert.deepEqual(approved, ["BCDF-2345"]);
  assert.equal(render().some(node => node.type === "Field"), false);
});
