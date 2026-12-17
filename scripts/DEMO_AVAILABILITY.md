# Measuring demo availability

Use only permitted observations of your own matches. This offline command does
not contact providers. Keep the input outside the repository. Use a fresh random
match alias within the study. Never enter account IDs, match URLs, tokens or
signed links. An alias must contain 1–64 ASCII letters, digits, underscores or
hyphens. Reuse it for observations of the same match and method.

Run from the checkout with Python 3.12.

```sh
python -m scripts.demo_availability < /private/study.availability.jsonl
```

Synthetic example with two observations of one match

```jsonl
{"source":"faceit","method":"user","match":"a","finished_at":"2026-01-01T10:00:00Z","observed_at":"2026-01-01T11:00:00Z","outcome":"downloaded"}
{"source":"faceit","method":"user","match":"a","finished_at":"2026-01-01T10:00:00Z","observed_at":"2026-01-03T10:00:00Z","outcome":"unavailable"}
```

Use UTF-8 JSON Lines, UTC timestamps at whole seconds and one unique observation
time per source, method and alias. The finish time stays constant in that group.
The limits are 10,000 lines and 1,024 bytes per line including the newline.
Sources are `faceit`, `steam` or `other`. Separate user-initiated downloads
(`user`) from an approved API (`api`). Keep different unlisted sources in separate studies.

- Use `downloaded` only for a complete, verified download. Use `unavailable`
  only when the source explicitly confirms the demo is unavailable.
- Record `metadata`, `denied`, `rate_limited`, `temporary_error` and
  `link_expired` separately. None of these establishes a download or removal.
- Each output row contains the source, method, outcome counts and elapsed
  seconds from match finish. The example gives `last_download_s=3600` and
  `first_unavailable_s=172800`. Missing bounds are null. Without a successful
  download, only the first confirmed absence is shown.
- A later download sets `recovered` and starts a new interval. Treat recovered
  samples as intermittent availability. Even an uninterrupted observation
  interval cannot establish a provider-wide retention policy.

Only successful output omits aliases and absolute timestamps. Keep raw records
private and check small samples for possible re-identification before sharing.
