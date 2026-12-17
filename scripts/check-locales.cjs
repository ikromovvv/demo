"use strict";

const path = require("node:path");

const targets = {
  web: "apps/web/lib/i18n.tsx",
  mobile: "apps/mobile/src/i18n.ts",
};

// These positive coaching findings intentionally have no practice drill.
const optionalDrills = new Set([
  "coach.adr_good.d", "coach.clutch_good.d", "coach.entry_good.d",
  "coach.flash_good.d", "coach.high_kast.d",
]);

function checkCatalog(ts, file, locales, allowedEmpty = new Set(), separate = []) {
  const files = new Map(separate.map((lang) => [lang, path.join(path.dirname(file), "locales", lang + ".ts")]));
  const program = ts.createProgram([file, ...files.values()], {
    allowImportingTsExtensions: true,
    jsx: ts.JsxEmit.Preserve,
    module: ts.ModuleKind.Preserve,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
    noEmit: true,
    noLib: true,
    types: [],
  });
  const source = program.getSourceFile(file);
  if (!source) return [`Could not read catalog ${file}`];

  const checker = program.getTypeChecker();
  const errors = [];
  const catalogs = new Map();

  function report(locale, node, message) {
    const origin = node.getSourceFile();
    const { line } = origin.getLineAndCharacterOfPosition(node.getStart());
    errors.push(`${path.relative(process.cwd(), origin.fileName)}:${line + 1} [${locale}] ${message}`);
  }

  for (const locale of [...locales, ...separate]) {
    const external = files.get(locale);
    const module = external ? program.getSourceFile(external) : source;
    if (!module) {
      errors.push(`Could not read catalog ${external}`);
      continue;
    }
    const entries = new Map();
    catalogs.set(locale, entries);

    function read(node, stack = new Set()) {
      if (ts.isAsExpression(node) || ts.isParenthesizedExpression(node) || ts.isSatisfiesExpression(node)) {
        read(node.expression, stack);
        return;
      }
      if (ts.isIdentifier(node)) {
        if (external && stack.size) {
          report(locale, node, "Separate catalogs require a literal object");
          return;
        }
        let symbol = checker.getSymbolAtLocation(node);
        if (symbol?.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
        const decl = symbol?.valueDeclaration;
        if (!decl || !ts.isVariableDeclaration(decl) || !decl.initializer ||
            !(decl.parent.flags & ts.NodeFlags.Const) || stack.has(decl)) {
          report(locale, node, `Cannot resolve catalog spread "${node.text}" to a constant object`);
          return;
        }
        read(decl.initializer, new Set([...stack, decl]));
        return;
      }
      if (!ts.isObjectLiteralExpression(node)) {
        report(locale, node, "Expected a static catalog object");
        return;
      }

      for (const prop of node.properties) {
        if (ts.isSpreadAssignment(prop)) {
          if (external) {
            report(locale, prop, "Separate catalogs require explicit translations without spreads");
            continue;
          }
          read(prop.expression, stack);
          continue;
        }
        if (!ts.isPropertyAssignment(prop) ||
            !(ts.isIdentifier(prop.name) || ts.isStringLiteral(prop.name)) ||
            !ts.isStringLiteralLike(prop.initializer)) {
          report(locale, prop, "Expected a static translation key and string");
          continue;
        }
        const key = prop.name.text;
        const value = prop.initializer.text;
        if (entries.has(key)) report(locale, prop, `Duplicate translation "${key}"`);
        if (!value.trim() && !(value === "" && allowedEmpty.has(key))) {
          report(locale, prop, `Empty translation "${key}"`);
        }
        entries.set(key, { value, prop });
      }
    }

    const declaration = module.statements
      .filter(ts.isVariableStatement)
      .filter((statement) => !external || (
        statement.declarationList.flags & ts.NodeFlags.Const &&
        statement.modifiers?.some((modifier) => modifier.kind === ts.SyntaxKind.ExportKeyword)
      ))
      .flatMap((statement) => [...statement.declarationList.declarations])
      .find((decl) => ts.isIdentifier(decl.name) && decl.name.text === locale);
    if (declaration?.initializer) {
      read(declaration.name);
    } else {
      report(locale, module, "Catalog declaration is missing");
    }
  }

  const base = catalogs.get("en");
  const placeholders = (value) => [...value.matchAll(/\{(\w+)\}/g)].map((match) => match[0]).sort();
  for (const [locale, entries] of catalogs) {
    if (locale === "en") continue;
    const origin = files.has(locale) ? program.getSourceFile(files.get(locale)) : source;
    if (files.has(locale) && base.size && entries.size === base.size) {
      for (const [other, previous] of catalogs) {
        if (other === locale) break;
        if (previous.size === base.size && [...base.keys()].every((key) =>
          previous.has(key) && entries.get(key)?.value === previous.get(key).value
        )) {
          report(locale, origin, `Catalog duplicates ${other === "en" ? "English" : other}`);
          break;
        }
      }
    }
    for (const [key, original] of base) {
      const entry = entries.get(key);
      if (!entry) {
        report(locale, origin, `Missing translation "${key}"`);
        continue;
      }
      const expected = placeholders(original.value);
      const actual = placeholders(entry.value);
      if (expected.join(" ") !== actual.join(" ")) {
        report(locale, entry.prop, `Translation "${key}" needs placeholders [${expected.join(", ")}], found [${actual.join(", ")}]`);
      }
    }
    for (const [key, entry] of entries) {
      if (!base.has(key)) report(locale, entry.prop, `Unexpected translation "${key}"`);
    }
  }

  return errors;
}

if (require.main === module) {
  const target = process.argv[2];
  if (!Object.hasOwn(targets, target)) {
    console.error("Usage: node scripts/check-locales.cjs web|mobile");
    process.exitCode = 2;
  } else {
    const root = path.resolve(__dirname, "..");
    const ts = require(require.resolve("typescript", { paths: [path.join(root, "apps", target)] }));
    const errors = checkCatalog(ts, path.join(root, targets[target]), ["en", "uz"], optionalDrills, ["ru", "tr", "es", "pt", "de", "fr"]);
    if (errors.length) {
      console.error(errors.join("\n"));
      process.exitCode = 1;
    } else {
      console.log(`${target} locale catalogs passed`);
    }
  }
}

module.exports = { checkCatalog };
