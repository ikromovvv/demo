# Translation catalogs

From the repository root, run these checks after installing each app's npm dependencies.

```sh
node scripts/check-locales.cjs web
node scripts/check-locales.cjs mobile
node --test scripts/check-locales.test.cjs
```

The checker reads the app's named catalog objects and follows constant spreads, including imported dictionaries. It reports repeated keys before an object spread can overwrite them. English defines the expected keys and the number of times each `{placeholder}` appears. Five intentional empty coaching drill descriptions are allowed.

## Adding a language

Create `apps/web/lib/locales/<code>.ts` and `apps/mobile/src/locales/<code>.ts`. Use an exported constant named after the language code. Type the literal object with `satisfies Record<Key, string>` using the client’s `Key` type. List the code in the separate catalog array passed to `checkCatalog` in `scripts/check-locales.cjs`.

Separate catalogs must contain explicit string entries. Spreads, aliases and wholesale copies of any previously checked catalog fail the checks. Brand names and shared terms may be identical. The checker verifies structure and placeholders. Review translations in context, including strings outside the catalog such as legal copy, provider messages and notifications.

The CI list is independent from the picker. Enable a reviewed language in the clients only after checking both catalogs, regional variants, stored preferences, fallback behavior and narrow layouts. To disable a language, remove it from the runtime selection and detection lists while preserving the saved choice.

## Browser smoke check

Open the local production build in a Playwright CLI session. From the repository root run the following command in that session.

```sh
playwright-cli run-code --filename scripts/locale-browser-smoke.cjs
```

The check opens an isolated French Canadian browser context, switches through the eight languages, and checks the home and login pages at 320, 360, 375, 390, 768, 1024 and 1440 CSS pixels. It checks the saved language after full navigation and looks for duplicate headings and horizontally clipped controls. The OAuth provider list is mocked. No sign-in is attempted. This check leaves physical-device behavior and live delivery unverified.
