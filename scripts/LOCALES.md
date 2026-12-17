# Translation catalogs

From the repository root, run these checks after installing each app's npm dependencies.

```sh
node scripts/check-locales.cjs web
node scripts/check-locales.cjs mobile
node --test scripts/check-locales.test.cjs
```

The checker reads the app's named catalog objects and follows constant spreads, including imported dictionaries. It reports repeated keys before an object spread can overwrite them. English defines the expected keys and the number of times each `{placeholder}` appears. Five intentional empty coaching drill descriptions are allowed.

When adding a language, define its catalog with static strings and add its declaration name to the locale list in `check-locales.cjs`. Run both app checks before exposing the language in the picker. Review translations in context and verify any copy defined outside the app's catalog, including legal copy and provider messages.
