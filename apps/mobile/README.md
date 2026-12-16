# DemoLens mobile (Expo / React Native)

Looks like the website (same colours, Inter, logo, icons) with the same five tabs: home (with the radar chart and takeaways), matches (with .dem upload), highlights (with video), analytics, ranking. A match has scoreboard, 2D replay, coach, economy, utility and video tabs. Behind the avatar: AI coach, friends, teams, tournaments, settings, support tickets and the Pro plan. Uzbek and English.

```powershell
npm install
npm start        # open with Expo Go on a phone on the same network
npm test         # pure logic tests
npm run typecheck
```

The sign-in screen asks for the server address. `EXPO_PUBLIC_API_URL` pre-fills the field. Release builds require HTTPS for sign-in, session restoration and uploads. In Expo development builds, HTTP is also accepted for localhost, IPv6 loopback and literal private IPv4 addresses. To connect from a phone on the same network, use the computer's LAN address (for example `192.168.1.5:8000`), run the API with `manage.py runserver 0.0.0.0:8000` and add that address to `ALLOWED_HOSTS`.

The token is kept in the system keychain or keystore (`expo-secure-store`). The web preview (`npm run web`) is for development only: it keeps the token in memory and the API must list its origin in `CORS_ALLOWED_ORIGINS`.

After a `.dem` upload, the app checks the analysis status for up to three minutes. The server can continue processing after the app stops checking. Refresh the match list later to see any new results.

Clips stream through the native `expo-video` player. The server must support HTTP byte-range requests for playback and seeking on iOS.

Remaining work includes push notifications, Steam / FACEIT / Google / Discord sign-in, store builds (needs Apple and Google developer accounts). Settings includes 2FA setup, API keys, webhooks and account deletion. OAuth application registration and data export are available on the website. Open the FACEIT filter under Matches to import a linked match. Open Settings to connect or disconnect Telegram.

### Replay imagery

Set `EXPO_PUBLIC_RADAR_URL=https://your-web-host.example/radars` before bundling to use the web radar manifest and authorized square map images. Serve `manifest.json` and its referenced files from that directory. Allow the web app origin to read the manifest if testing Expo Web across origins. The URL is public. Keep credentials out of it. Without imagery or calibration the replay uses a grid. Heatmap totals count live player samples across the match.

### Dependency checks

Use Node 24 for installs and checks. The lockfile pins the minimatch implementation used by Expo fingerprinting and the selector parser used by react-native-svg. When updating these dependencies run `npm ci`, `npm audit`, `npm test`, `npm run typecheck` and both native Expo exports. Remove overrides once the parent packages include compatible fixes.
