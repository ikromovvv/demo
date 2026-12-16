# DemoLens mobile (Expo / React Native)

First version: sign in (with two-factor), match list, match scoreboard and highlights, analytics, notifications. Uzbek and English.

```powershell
npm install
npm start        # open with Expo Go on a phone on the same network
npm test         # pure logic tests
npm run typecheck
```

The sign-in screen asks for the server address. From a phone use the computer's LAN address (for example `192.168.1.5:8000`), run the API with `manage.py runserver 0.0.0.0:8000` and add that address to `ALLOWED_HOSTS`. `EXPO_PUBLIC_API_URL` pre-fills the field. Plain http is accepted for development and flagged when the server is not on the local network; a release must use https.

The token is kept in the system keychain or keystore (`expo-secure-store`). The web preview (`npm run web`) is for development only: it keeps the token in memory and the API must list its origin in `CORS_ALLOWED_ORIGINS`.

Not yet: push notifications, Steam / FACEIT / Google / Discord sign-in, replay and video playback, store builds (needs Apple and Google developer accounts).
