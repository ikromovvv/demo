# demolens (JavaScript)

No dependencies. Create a key in DemoLens → Settings → Developer API keys.

```js
import { DemoLens, verifyWebhook } from "demolens";

const dl = new DemoLens("dl_...", { baseUrl: "https://your-host/api/v1" });
console.log(await dl.stats());
console.log(await dl.matches(5));

// Express: use express.raw({ type: "application/json" }) so you get the exact bytes
const ok = verifyWebhook(secret, req.get("X-DemoLens-Signature"), req.body);
```

Scopes: `profile:read` → `me()`, `stats:read` → `stats()`, `matches:read` → `matches()`. Limit: 1000 requests/hour per key.
Errors reject with `DemoLensError` (`status`, `detail`).
