# DemoLens mobile (Expo / React Native)

Looks like the website (same colours, Inter, logo, icons) with the same five tabs: home (with the radar chart and takeaways), matches (with .dem upload), highlights (with video), analytics, ranking. A match has scoreboard, 2D replay, coach, economy, utility and video tabs. Behind the avatar: AI coach, friends, teams, tournaments, settings, support tickets and the Pro plan.

In settings, open the devices panel and enter the code shown on your own computer. Review it before confirming. The computer appears after it exchanges the approval for a session. If you stop waiting or the request times out, check the computer and refresh the list before retrying. Stopping the request cannot undo an approval already received by the server.

```powershell
npm install
npm start        # open with Expo Go on a phone on the same network
npm test         # pure logic tests
npm run typecheck
```

The sign-in screen asks for the server address. `EXPO_PUBLIC_API_URL` pre-fills the field. Release builds require HTTPS for sign-in, session restoration and uploads. In Expo development builds, HTTP is also accepted for localhost, IPv6 loopback and literal private IPv4 addresses. To connect from a phone on the same network, use the computer's LAN address (for example `192.168.1.5:8000`), run the API with `manage.py runserver 0.0.0.0:8000` and add that address to `ALLOWED_HOSTS`.

The API base and token are kept together in one record in the system keychain or keystore (`expo-secure-store`). The web preview (`npm run web`) is for development only: it keeps the token in memory and the API must list its origin in `CORS_ALLOWED_ORIGINS`.

After a `.dem` upload, the app checks the analysis status for up to three minutes. The server can continue processing after the app stops checking. Refresh the match list later to see any new results.

Clips stream through the native `expo-video` player. The server must support HTTP byte-range requests for playback and seeking on iOS.

Remaining work includes live push delivery checks, live Steam / FACEIT / Google / Discord sign-in tests and store builds (needs Apple and Google developer accounts). Settings includes 2FA setup, API keys, webhooks, account data export and account deletion. In Settings, review the developer, permissions and access dates of a connected app. Confirm its name to disconnect it. The app list can be retried independently. Register OAuth applications on the website. Open the FACEIT filter under Matches to import a linked match. Open Settings to connect or disconnect Telegram.

### Coach chat

With AI enabled, open Coach after at least three analyzed matches. The app asks for [chat progress](../../services/core-api/aigw/README.md#chat-progress-on-wsgi) and accepts ordinary JSON when the server has streaming turned off. The generated character count reflects progress. The answer appears once the server has checked the entire response. Check any flagged numbers against the underlying matches.

Stop keeps the question in the editor. A request already sent to the provider may still count toward the monthly allowance. The app does not automatically submit a second request. On Android and iOS staging builds, check that progress arrives before the final answer, that a network drop preserves the question and that leaving the screen prevents late updates. Check the provider ledger separately for each submitted question.

### Session upgrade and recovery

The upgrade requires one fresh sign-in for anyone with an older, separately saved token. Check the displayed server before signing in. The previous server preference can prefill the field, but it cannot select the destination for a restored token. Removing the old local token does not revoke the session on the server. Review active sessions and revoke unused ones from a trusted device.

Test a cold restart, password change, switching accounts and servers, and offline sign-out on both native platforms. A late response from the previous account must leave the current profile and notifications unchanged. If secure storage cannot delete or overwrite a record, the app warns that it may remain on the device. Revoke that session from a trusted device before handing the phone to someone else. For rollback, revoke affected sessions and require a fresh login. Do not copy credentials back to separate keys.

### Social sign-in on iOS and Android

Use a rebuilt native app with the [Expo browser session](https://docs.expo.dev/versions/latest/sdk/webbrowser/). Before distribution, verify control of the domain used for the [reverse-domain scheme](https://www.rfc-editor.org/rfc/rfc8252.html#section-7.1) and check for conflicting handlers. The app and API must agree on `uz.demolens.app://auth/callback`. Keep the provider callbacks on the API, never on the custom scheme.

1. Set `PUBLIC_API_URL` to the trusted HTTPS API origin. Register the corresponding Google, Discord and FACEIT callbacks on this same origin under `/api/v1/auth/`. Configure credentials only on the server. Use a shared Redis cache across all API processes. Exclude query strings and redirect headers from proxy logs and telemetry.
2. Upgrade every API process with `MOBILE_SOCIAL_ENABLED=0`. Enable it on staging only after the upgrade. The system browser receives a single-use launch ticket. The app retains its own state and [S256 verifier](https://www.rfc-editor.org/rfc/rfc7636.html#section-4.2) in memory. Complete any second factor within two minutes of the callback. Restart sign-in if the app exits.
3. On each OS test all configured providers, cancellation, switching server, an expired code, 2FA and a recovery code. Check that web sign-in and account linking still work. For rollback disable the flag on all workers, wait at least ten minutes for signed browser state to expire before downgrading, then verify password and web sign-in.

### Mobile push

Use a native development or release build linked to your EAS project. The app reads the project UUID from Expo Constants. Configure the Android package and FCM v1 credentials or the iOS bundle identifier and APNs credentials for the target environment. Rebuild after adding the notifications plugin. Keep provider credentials out of Git. See the [Expo setup guide](https://docs.expo.dev/push-notifications/push-notifications-setup/) and [delivery receipts](https://docs.expo.dev/push-notifications/sending-notifications/).

Apply the accounts migration, update the API and Celery workers, and configure Redis. Leave `MOBILE_PUSH_ENABLED=0` until the server and native build are ready for a staging test. If the Expo project requires enhanced push security, set `EXPO_ACCESS_TOKEN` only on the worker. Enable mobile push on the API and worker together. Do not use eager Celery execution for live delivery.

In Settings, enable mobile notifications on the intended device. Check both granting and denying permission. Verify that the lock screen shows only a generic notification, then disable the channel and confirm that further notices stop. Verify online sign-out and remote session revocation separately. Offline sign-out clears local login state, but the server may still have the previous session. Revoke that session from another signed-in device when online. Already submitted messages can still arrive.

### Replay imagery

Set `EXPO_PUBLIC_RADAR_URL=https://your-web-host.example/radars` before bundling to use the web radar manifest and authorized square map images. Serve `manifest.json` and its referenced files from that directory. Allow the web app origin to read the manifest if testing Expo Web across origins. The URL is public. Keep credentials out of it. Without imagery or calibration the replay uses a grid. Heatmap totals count live player samples across the match.

### Dependency checks

Use Node 24 for installs and checks. The lockfile pins the minimatch implementation used by Expo fingerprinting and the selector parser used by react-native-svg. When updating these dependencies run `npm ci`, `npm audit`, `npm test`, `npm run typecheck` and both native Expo exports. Remove overrides once the parent packages include compatible fixes.

## Foreground live updates

Follow the [relay setup](../../docs/REALTIME.md). The app exchanges its authenticated session for a single-use ticket and connects to the API host while active. For native builds with a separate website origin, set `EXPO_PUBLIC_FRONTEND_ORIGIN` to the exact relay `FRONTEND_URL` (scheme, host and optional port only) before building. Otherwise native clients use the API origin. Expo web uses the browser origin. Keep the relay origin check enabled.

Test on Android and iOS with two accounts. Check the badge and Alerts, the dashboard and match list after analysis, Highlights and a pending video. Background the app, then resume after an update. Switch accounts while a read is outstanding. Stop the relay and confirm manual refresh and periodic REST reads still work. Reconnect and verify a new ticket is used without submitting any new render.

## Private account export

Use Settings to request your account JSON. Choose a private folder on Android
and iOS. Browsers manage their own download location. The export can include
private match history, notifications and account details. Signing out or
deleting the account cannot remove copies you already saved.

Before releasing, try the native picker on both platforms. Check cancellation,
read-only folders, a full disk, switching accounts while waiting and large
exports on low-memory devices. Check that the profile ID matches the intended
account and that no partial export remains after a failed write. Roll back by
removing the Settings control. The export API and database stay unchanged.

### Check release identifiers locally

Set the following environment variables using the identifiers registered for the
target app and Expo project.

| Variable | Value |
| --- | --- |
| `DEMOLENS_ANDROID_PACKAGE` | Android application ID |
| `DEMOLENS_IOS_BUNDLE_IDENTIFIER` | iOS bundle identifier |
| `DEMOLENS_EAS_PROJECT_ID` | EAS project UUID |

Run `npm run check:release` from this directory to check their format offline.
Set `DEMOLENS_MOBILE_RELEASE=1` in the release build environment to apply the
identifiers and reject missing or malformed values. Without that switch,
Expo uses the defaults in `app.json`. Preview the resolved configuration with
`npx expo config --type public` in the same environment.

Use public identifiers only. Signing credentials belong in the release
provider's credential store. The local check verifies syntax. Release acceptance
still requires store ownership, signing, device testing and push delivery tests.

Native MP4 export requires a build with expo-sharing. Use Save for the gallery or Share for the system share sheet. You can cancel before delivery to the OS. A new ticket is requested once if the previous download reports 401, 403 or 404. Only the local file is handed to the share sheet. Android retains the cached copy for ten minutes so the receiving app has time to open it. After an interrupted cleanup, stale files may remain until the next export.
