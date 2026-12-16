import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";

const load = createRequire(import.meta.url);

test("Expo fingerprint globs retain dotfile and nested path matching", () => {
  const { isIgnoredPath } = load("@expo/fingerprint/build/utils/Path");
  assert.equal(isIgnoredPath("assets/.cache/file.png", ["assets/**/*.png"]), true);
  assert.equal(isIgnoredPath("assets/app.svg", ["assets/**/*.png"]), false);
});

test("SVG selectors support descendant and attribute matching with the pinned parser", () => {
  const { is } = load("css-select");
  const parent = { type: "tag", name: "svg", attribs: {}, parent: null };
  const icon = { type: "tag", name: "path", attribs: { fill: "red" }, parent };
  assert.equal(is(icon, 'svg > path[fill="red"]'), true);
  assert.equal(is(icon, "g > path"), false);
});
