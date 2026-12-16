# DemoLens mobile (Expo / React Native)

Looks like the website (same colours, Inter, logo, icons) with the same five tabs: home (with the radar chart and takeaways), matches (with .dem upload), highlights (with video), analytics, ranking. A match has scoreboard, 2D replay, coach, economy, utility and video tabs. Behind the avatar: AI coach, friends, teams, tournaments, settings, support tickets and the Pro plan. Uzbek and English.

```powershell
npm install
npm start        # open with Expo Go on a phone on the same network
npm test         # pure logic tests
npm run typecheck
```

The sign-in screen asks for the server address. From a phone use the computer's LAN address (for example `192.168.1.5:8000`), run the API with `manage.py runserver 0.0.0.0:8000` and add that address to `ALLOWED_HOSTS`. `EXPO_PUBLIC_API_URL` pre-fills the field. Plain http is accepted for development and flagged when the server is not on the local network; a release must use https.

The token is kept in the system keychain or keystore (`expo-secure-store`). The web preview (`npm run web`) is for development only: it keeps the token in memory and the API must list its origin in `CORS_ALLOWED_ORIGINS`.

Videos are downloaded to the app's cache before playing, because the development server cannot stream byte ranges.

Not yet: map pictures and heatmaps in the replay, push notifications, Steam / FACEIT / Google / Discord sign-in, store builds (needs Apple and Google developer accounts). 2FA setup, API keys, webhooks, OAuth applications, data export, account deletion, FACEIT import and Telegram linking stay on the website.
