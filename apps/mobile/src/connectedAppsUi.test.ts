import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { compileFunction } from "node:vm";
import { Children, isValidElement, type ReactElement, type ReactNode } from "react";
import { Fragment, jsx } from "react/jsx-runtime";
import ts from "typescript";
import { Api } from "./api.ts";
import * as appState from "./account/connectedAppsState.ts";
import { translate } from "./i18n.ts";

type Props = { children?: ReactNode; title?: string; onPress?: () => void };
function nodes(tree: ReactNode): ReactElement<Props>[] {
  return Children.toArray(tree).flatMap(node => isValidElement<Props>(node) ? [node, ...nodes(node.props.children)] : []);
}

test("connected app details and named confirmation render inside the panel", () => {
  const { outputText } = ts.transpileModule(readFileSync(new URL("./account/ConnectedAppsPanel.tsx", import.meta.url), "utf8"), {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const api = new Api("https://demo.example", "fixture");
  const revoked: number[] = [];
  const panel = { refresh() {}, close() {}, revoke(id: number) { revoked.push(id); } };
  let scope = { api, token: api.token };
  const app = {
    app_id: 7, name: "Replay Viewer", developer: "Test Developer", scopes: ["profile:read", "new:read"],
    since: "2026-12-17T00:00:00Z", last_used_at: null,
  };
  const snapshot = { apps: [app], pending: null, loadFailed: false, revokeFailed: false };
  const state: unknown[] = [{ scope, snapshot, panel }, null];
  let stateIndex = 0;
  const t = translate("en");
  const imports: Record<string, unknown> = {
    "react/jsx-runtime": { Fragment, jsx, jsxs: jsx },
    react: {
      useLayoutEffect: () => {}, useMemo: () => scope,
      useState: () => {
        const index = stateIndex++;
        return [state[index], (next: unknown) => { state[index] = next; }];
      },
    },
    "react-native": { ActivityIndicator: "ActivityIndicator", Text: "Text", View: "View" },
    "../ui": { useApp: () => ({ api, t, regional: { dateTime: (date: Date) => date.toISOString() } }), Button: "Button", c: {}, s: {} },
    "./connectedAppsState": appState,
  };
  const screen: { ConnectedAppsPanel?: (props: { refreshKey: object }) => ReactNode } = {};
  compileFunction(outputText, ["require", "exports"])((id: string) => {
    assert.ok(id in imports, id);
    return imports[id];
  }, screen);
  const render = () => { stateIndex = 0; return nodes(screen.ConnectedAppsPanel!({ refreshKey: app })); };
  const has = (text: string) => render().some(node => node.props.children === text);
  const button = (title: string) => render().find(node => node.props.title === title)?.props;
  assert.ok(has(t("appsDeveloper", { name: app.developer })));
  assert.ok(has(t("appsScopes", { scopes: `${t("appsScopeProfile")} · new:read` })));
  assert.ok(has(t("appsSince", { date: new Date(app.since).toISOString() })));
  assert.ok(has(t("appsLastUsed", { date: t("appsNever") })));
  button(t("disconnect"))!.onPress!();
  assert.ok(has(t("appsConfirm", { name: app.name })));
  assert.deepEqual(revoked, []);
  button(t("cancel"))!.onPress!();
  assert.deepEqual(revoked, []);
  button(t("disconnect"))!.onPress!();
  button(t("disconnect"))!.onPress!();
  assert.deepEqual(revoked, [app.app_id]);

  button(t("disconnect"))!.onPress!();
  api.token = "other";
  scope = { api, token: api.token };
  assert.equal(button(t("disconnect")), undefined);
  assert.equal(has(app.name), false);
  assert.equal(has(t("appsConfirm", { name: app.name })), false);
});
