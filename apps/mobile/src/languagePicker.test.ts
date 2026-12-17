import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { compileFunction } from "node:vm";
import ts from "typescript";
import { enabledLanguages, languageNames } from "./locale.ts";

const require = createRequire(import.meta.url);
const source = readFileSync(new URL("./LanguagePicker.tsx", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});

test("the language picker keeps all eight choices scrollable and the close button outside the list", () => {
  let open = true;
  let selected: string | undefined;
  const exports: { LanguagePicker?: (props: { lang: string; onChange: (value: string) => void }) => any } = {};
  const native = {
    Modal: "Modal", Pressable: "Pressable", ScrollView: "ScrollView", Text: "Text", View: "View",
    StyleSheet: { create: (styles: unknown) => styles },
  };
  compileFunction(outputText, ["require", "exports"])((id: string) => {
    if (id === "react") return { useState: () => [open, (value: boolean) => { open = value; }] };
    if (id === "react-native") return native;
    if (id === "./locale") return { enabledLanguages, languageNames };
    if (id === "./theme") return { c: {}, F: {}, s: {} };
    return require(id);
  }, exports);
  assert.ok(exports.LanguagePicker);

  const tree = exports.LanguagePicker({ lang: "de", onChange: (value) => { selected = value; } });
  const [, modal] = tree.props.children;
  assert.equal(modal.props.visible, true);
  const panel = modal.props.children.props.children;
  assert.equal(panel.props.style[1].maxHeight, "100%");
  const [heading, options, close] = panel.props.children;
  assert.equal(heading.props.children, "Sprache");
  assert.equal(options.type, "ScrollView");
  assert.equal(options.props.style.flexShrink, 1);
  assert.equal(close.props.children.props.children, "Schließen");

  const rows = options.props.children;
  assert.deepEqual(rows.map((row: { key: string }) => row.key), enabledLanguages);
  for (const [index, language] of enabledLanguages.entries()) {
    const row = rows[index];
    assert.equal(row.props.accessibilityLanguage, language);
    assert.equal(row.props.accessibilityState.checked, language === "de");
    assert.equal(row.props.children[0].props.children, languageNames[language]);
  }

  rows[rows.length - 1].props.onPress();
  assert.equal(selected, "fr");
  assert.equal(open, false);
});
