# AI provider configuration and evaluation

The AI gateway reads the operator's provider selection from `AI_PROVIDER`. The default is `anthropic`. To enable the optional Chat Completions adapter, set `AI_PROVIDER=openai_compatible` and `AI_OPENAI_ENABLED=1` together. Set these values on the server before enabling traffic.

| Setting | Value |
|---|---|
| `AI_MODEL` | Model identifier accepted by the endpoint |
| `AI_OPENAI_ENDPOINT` | Trusted HTTPS URL ending in `/chat/completions` |
| `AI_OPENAI_API_KEY` | Bearer credential from the server's secret store |
| `AI_OPENAI_SERVED_MODEL` | Exact model identifier returned by the endpoint when it differs from `AI_MODEL` |
| `AI_OPENAI_INPUT_USD_PER_MTOK` | Operator-verified rate in USD per million prompt tokens |
| `AI_OPENAI_OUTPUT_USD_PER_MTOK` | Operator-verified rate in USD per million completion tokens |

The adapter sends `store: false`, requests one nonstreaming completion and disables redirects. Use an endpoint that supports those fields, `max_completion_tokens` and token usage with a model identifier. Handle provider data terms and training consent separately before routing any real user data. The coaching endpoints send structured findings and the user's chat text. Keep credentials, demos and identifiers out of chat text. Changing provider requires an operator configuration change. The gateway keeps its current monthly spend check and records prices from confirmed token usage. The internal allowance can be exceeded by in-flight requests. Use the provider's hard spending limit for an external spend ceiling. The adapter applies the configured input rate to all prompt tokens. Check provider invoices separately if cached input discounts apply. Restore `AI_PROVIDER=anthropic` and the previous Anthropic `AI_MODEL` value to roll back. Saved reports and usage rows remain readable.

## Offline evaluation

Run `python -m aigw.evaluation /path/to/reviewed-cases.json` from `services/core-api`. The command reads a local JSON array and does not call a provider. Include these fields per case.

| Field | Meaning |
|---|---|
| `id` | Dataset case identifier without personal data |
| `language`, `model` | Answer language and exact model version |
| `evidence`, `answer` | De-identified context and captured answer |
| `expected_ungrounded`, `expected_accusation` | Expert-labeled unsupported numbers in order and a boolean accusation label |
| `expert_acceptable` | Optional expert verdict for the whole answer |
| `provider_latency_ms`, `billed_usd` | Optional measured provider latency and actual billed amount |

The report groups labels and measured inputs by language and model, reports local grounding-check latency separately, and omits evidence and answer text. Missing provider observations remain null. Synthetic tests cover the evaluation pipeline. Provider rollout still calls for a separately approved endpoint and measured evaluation on reviewed cases.
