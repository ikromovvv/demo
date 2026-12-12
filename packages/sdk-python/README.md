# demolens (Python)

No dependencies. Create a key in DemoLens → Settings → Developer API keys.

```python
from demolens import DemoLens, verify_webhook

dl = DemoLens("dl_...", base_url="https://your-host/api/v1")
print(dl.stats())
print(dl.matches(limit=5))

# In your webhook receiver, use the RAW body bytes:
ok = verify_webhook(secret, request.headers["X-DemoLens-Signature"], raw_body)
```

Scopes: `profile:read` → `me()`, `stats:read` → `stats()`, `matches:read` → `matches()`. Limit: 1000 requests/hour per key.
Errors raise `DemoLensError(status, message)`.
