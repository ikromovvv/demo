"use strict";

const assert = require("node:assert/strict");
const { mkdirSync, mkdtempSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const path = require("node:path");
const { test } = require("node:test");
const { checkCatalog } = require("./check-locales.cjs");

const ts = require(require.resolve("typescript", { paths: [path.resolve(__dirname, "../apps/web")] }));

function check(t, catalog, allowedEmpty = new Set()) {
  const dir = mkdtempSync(path.join(tmpdir(), "demolens-locales-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  writeFileSync(path.join(dir, "extras.ts"), 'export const extras = { msg: "Hi {name} {count} {count}" };');
  const file = path.join(dir, "catalog.ts");
  writeFileSync(file, catalog);
  return checkCatalog(ts, file, ["en", "uz"], allowedEmpty);
}

test("reads imported spreads, allows declared empty drills, and preserves repeated placeholders", (t) => {
  assert.deepEqual(check(t, `
    import { extras as messages } from "./extras.ts";
    const en = { ...messages, "coach.good.d": "" } as const;
    const uz = { msg: "{count} Salom {name} {count}", "coach.good.d": "" };
  `, new Set(["coach.good.d"])), []);
});

test("rejects missing and extra keys, duplicate keys across spreads, empty strings and lost placeholders", (t) => {
  const errors = check(t, `
    import { extras } from "./extras.ts";
    const en = { ...extras, msg: "Hi {name} {count} {count}", first: "One", blank: "Text" };
    const uz = { msg: "Salom {name} {count}", blank: " ", extra: "Extra" };
  `);
  assert.equal(errors.length, 5, errors.join("\n"));
  for (const diagnostic of [
    'Duplicate translation "msg"',
    'Empty translation "blank"',
    'Missing translation "first"',
    'Unexpected translation "extra"',
    'needs placeholders [{count}, {count}, {name}], found [{count}, {name}]',
  ]) {
    assert.ok(errors.some((error) => error.includes(diagnostic)), diagnostic);
  }
});

test("rejects computed inputs and unknown spreads instead of silently skipping them", (t) => {
  const errors = check(t, `
    const en = { ...unresolved, [someKey]: "Computed" };
    const uz = { label: makeLabel() };
  `);
  assert.equal(errors.length, 3);
  assert.ok(errors.some((error) => error.includes("Cannot resolve catalog spread")));
  assert.equal(errors.filter((error) => error.includes("Expected a static translation key and string")).length, 2);
});

test("rejects an absent locale declaration", (t) => {
  assert.match(check(t, 'const en = {};').join("\n"), /\[uz\] Catalog declaration is missing/);
});

test("checks separate named catalogs before enabling a language in clients", (t) => {
  const dir = mkdtempSync(path.join(tmpdir(), "demolens-locales-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  mkdirSync(path.join(dir, "locales"));
  const file = path.join(dir, "catalog.ts");
  writeFileSync(file, 'export const en = { msg: "Hi {name}", drill: "" };');
  const run = (catalog) => {
    if (catalog) writeFileSync(path.join(dir, "locales/ru.ts"), catalog);
    return checkCatalog(ts, file, ["en"], new Set(["drill"]), ["ru"]).join("\n");
  };
  assert.match(run(), /Could not read catalog/);
  assert.equal(run('export const ru = { msg: "Привет, {name}", drill: "" } as const;'), "");
  assert.match(run('const ru = {};'), /Catalog declaration is missing/);
  assert.match(run('export const ru = { msg: "Hi {name}", drill: "" };'), /duplicates English/);
  assert.match(run('import { en } from "../catalog"; export const ru = { ...en };'), /without spreads/);
  assert.match(run('import { en } from "../catalog"; export const ru = en;'), /literal object/);
  const errors = run('export const ru = { msg: "", msg: "Привет", extra: "Да" };');
  for (const text of ["Empty translation", "Duplicate translation", "needs placeholders", "Unexpected translation", "Missing translation"]) {
    assert.ok(errors.includes(text), errors);
  }
});

test("checks Turkish independently and rejects a copied Russian catalog", (t) => {
  const dir = mkdtempSync(path.join(tmpdir(), "demolens-locales-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  mkdirSync(path.join(dir, "locales"));
  const file = path.join(dir, "catalog.ts");
  writeFileSync(file, 'const en = { hello: "Hi {name}", brand: "DemoLens" };');
  writeFileSync(path.join(dir, "locales/ru.ts"), 'export const ru = { hello: "Привет, {name}", brand: "DemoLens" };');
  const checkTurkish = (text) => {
    writeFileSync(path.join(dir, "locales/tr.ts"), `export const tr = { ${text} };`);
    return checkCatalog(ts, file, ["en"], new Set(), ["ru", "tr"]).join("\n");
  };
  assert.equal(checkTurkish('hello: "Merhaba {name}", brand: "DemoLens"'), "");
  assert.match(checkTurkish('brand: "DemoLens", hello: "Привет, {name}"'), /tr\.ts:1 \[tr\] Catalog duplicates ru/);
  assert.match(checkTurkish('brand: "DemoLens"'), /tr\.ts:1 \[tr\] Missing translation "hello"/);
  assert.match(checkTurkish('hello: "Merhaba", brand: "DemoLens"'), /\[tr\].*needs placeholders/);
});
