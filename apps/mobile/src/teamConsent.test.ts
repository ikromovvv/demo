import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { compileFunction } from "node:vm";
import { Children, isValidElement, type ReactElement, type ReactNode } from "react";
import { Fragment, jsx } from "react/jsx-runtime";
import ts from "typescript";
import { Api } from "./api.ts";
import { translate } from "./i18n.ts";
import { show } from "./logic.ts";
import { enabledLanguages } from "./locale.ts";

const { outputText } = ts.transpileModule(readFileSync(new URL("./screens/Social.tsx", import.meta.url), "utf8"), {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});

type Props = { children?: ReactNode };
function nodes(tree: ReactNode): ReactElement<Props>[] {
  return Children.toArray(tree).flatMap(node => isValidElement<Props>(node) ? [node, ...nodes(node.props.children)] : []);
}

test("the consent notice precedes acceptance in each language and sharing remains a separate action", async t => {
  const api = new Api("https://demo.example", "owner");
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  const mutations: Promise<unknown>[] = [];
  const notices = new Set<string>();
  for (const lang of enabledLanguages) {
    const translateHere = translate(lang);
    const imports: Record<string, unknown> = {
      "react/jsx-runtime": { Fragment, jsx, jsxs: jsx },
      react: { useState: (value: unknown) => [value, () => {}] },
      "react-native": { Text: "Text", View: "View" },
      "../kit": {
        Item: "Item", Link: "Link", Field: "Field", Head: "Head", Toggle: "Toggle",
        useAction: () => ({ busy: false, run: (mutation: () => Promise<unknown>) => mutations.push(mutation()) }),
      },
      "../ui": { useApp: () => ({ api, me: { id: 9 }, t: translateHere }), Button: "Button", Page: "Page", Tag: "Tag", s: {}, c: {} },
      "../nav": { useNav: () => ({}) },
      "../logic": { show },
      "../teamComparison": { canCompareTeams: () => false },
      "./Friends": {},
      "./TeamComparison": {},
    };
    const module: Record<string, (...args: any[]) => any> = {};
    compileFunction(outputText, ["require", "exports"])((id: string) => {
      assert.ok(id in imports, id);
      return imports[id];
    }, module);

    const notice = translateHere("team.shareNote");
    notices.add(notice);
    const inviteTree = module.Teams().props.children({
      teams: [], invites: [{ id: 13, team: "Fixture", from: "Owner", role: "member" }],
    }, () => {});
    const row = nodes(inviteTree);
    const noticeIndex = row.findIndex(node => node.props.children === notice);
    const inviteIndex = row.findIndex(node => node.type === "Item");
    assert.ok(noticeIndex >= 0 && noticeIndex < inviteIndex);
    const invite = row[inviteIndex] as ReactElement<{ right: ReactElement<{ children: ReactElement<{ onPress: () => void }>[] }> }>;

    if (lang === "en") {
      invite.props.right.props.children[0].props.onPress();
      const member = { user_id: 9, name: "Owner", role: "owner" };
      const matchTeam = { tag: "FT", name: "Fixture", my_role: "owner", my_user_id: 9, my_share_stats: false, roster: [member] };
      const screen = module.Team({ id: 7 }).type({ id: 7 });
      const teamNodes = (sharing: boolean) => nodes(screen.props.children({
        team: { ...matchTeam, my_share_stats: sharing },
        stats: { team: null, members: [{ ...member, shared: sharing, career: null }] },
      }, () => {}, 0));
      const toggleFor = (sharing: boolean) => teamNodes(sharing).find(node => node.type === "Toggle") as
        ReactElement<{ value: boolean; onChange: (value: boolean) => void }>;
      const shared = teamNodes(true);
      assert.ok(shared.some(node => node.props.children === `${translateHere("rating")} – · K/D – · ADR –`));
      assert.ok(!shared.some(node => node.props.children === translateHere("notShared")));
      assert.ok(teamNodes(false).some(node => node.props.children === translateHere("notShared")));
      assert.equal(toggleFor(false).props.value, false);
      toggleFor(false).props.onChange(true);
      assert.equal(toggleFor(true).props.value, true);
      toggleFor(true).props.onChange(false);
    }
  }
  assert.equal(notices.size, enabledLanguages.length);

  await Promise.all(mutations);
  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, init] }) =>
    [new URL(String(url)).pathname, init?.method, JSON.parse(String(init?.body))]), [
    ["/api/v1/auth/teams/invites", "POST", { id: 13, accept: true }],
    ["/api/v1/auth/teams/7/members/9", "PATCH", { share_stats: true }],
    ["/api/v1/auth/teams/7/members/9", "PATCH", { share_stats: false }],
  ]);
});
