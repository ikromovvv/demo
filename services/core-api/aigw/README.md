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

The adapter sends `store: false`, requests one completion without streaming by default and disables redirects. Use an endpoint that supports those fields, `max_completion_tokens` and token usage with a model identifier. Handle provider data terms and training consent separately before routing any real user data. The coaching endpoints send structured findings and the user's chat text. Keep credentials, demos and identifiers out of chat text. Changing provider requires an operator configuration change. The gateway keeps its current monthly spend check and records prices from confirmed token usage. The internal allowance can be exceeded by in-flight requests. Use the provider's hard spending limit for an external spend ceiling. The adapter applies the configured input rate to all prompt tokens. Check provider invoices separately if cached input discounts apply. Restore `AI_PROVIDER=anthropic` and the previous Anthropic `AI_MODEL` value to roll back. Saved reports and usage rows remain readable.

## Chat progress on WSGI

Leave `AI_CHAT_STREAM_ENABLED=0` until staging verifies provider usage, proxy buffering and worker capacity. When enabled, an authenticated `POST /api/v1/ai/chat` with JSON `stream: true` returns newline-delimited JSON. Include `application/json` in Accept for preflight errors and compatibility. A disabled flag or omitted field keeps the ordinary JSON response. Never repeat a paid request automatically when the stream ends.

The web and mobile apps display character counts from provider output, coalesced to at most ten updates per second. They accept the answer only after the server checks the entire text. A late accusation discards the whole answer. The server sends a start event, optional progress events and one done or error event. An incomplete stream has no usable answer. Older clients can continue using JSON.

- For staging, use the synchronous WSGI deployment with response buffering disabled at the proxy. Confirm incremental delivery on the actual route. Check both a completed chat and a disconnect during generation. Verify exactly one usage row for each confirmed call, including discarded answers. The OpenAI-compatible endpoint must accept `stream_options.include_usage` and provide a final usage event before `[DONE]`.
- Stop ends display. Once a provider call starts, the worker continues reading for final usage even if the browser disconnects. This occupies one worker slot. Check concurrent chats alongside unrelated API requests on the smallest target host. The parser limits the stream to 2 MiB, 4096 data events, 64 KiB per event and 32 KiB of JSON-escaped answer text and checks a 120-second deadline between reads. The 15-second socket timeout limits inactivity. These checks cannot preempt a stalled operating system call.
- Alert on streams ending without confirmed usage. Compare against provider invoices before adjusting spend. Never infer a token count from characters. Keep chat content, credentials and raw events out of logs. Set a provider spending ceiling before enabling real traffic.
- Roll back by setting `AI_CHAT_STREAM_ENABLED=0` and restarting API processes gracefully. Allow active calls to finish accounting. Verify a single JSON reply and one usage row. No schema changes are required.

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

### Independent blind review

Use a local JSON dataset with `id`, `language`, `model`, `answer` and `evidence` per case. The last two fields are text. Use consented cases and remove personal identifiers, secrets and provider-identifying boilerplate from the text before exporting. Reviewers need the answer and relevant evidence.

From `services/core-api`, create a fresh packet and keep its private index with the dataset. Use a private working directory for all inputs and outputs. Run the command with a restricted umask before redirecting stdout.

```sh
(umask 077 && set -C && python -m aigw.blind_review export coach.json --index coach-index.json > coach-packet.json)
```

Give reviewers only the packet. Each case has a randomly ordered opaque `id`, a `digest`, a language, the answer and its evidence. Have reviewers work independently and return one local JSON document each. Use a distinct reviewer label for each person. Copy the case ID and digest from the packet. For each case, assess whether the reply quotes numbers unsupported by the evidence, accuses a player of cheating, and is acceptable as coaching overall. Leave the judgment out if the reviewer cannot assess that case.

```json
{
  "reviewer": "reviewer-a",
  "judgments": [
    {
      "id": "<id from packet>",
      "digest": "<digest from packet>",
      "unsupported_number": true,
      "accusation": false,
      "acceptable": false
    }
  ]
}
```

```sh
python -m aigw.blind_review summarize coach.json judgments-a.json judgments-b.json --index coach-index.json
```

The report groups aggregate counts by language and model. It reports missing cases, coverage, and how often independent reviewers disagree on each flag when multiple people assess the same case. It counts differences between each judgment and the automated numeric and accusation checks separately. Add `--require-complete` to reject a report with any case that has no judgment. Use `--require-comparable-reviews` for disagreement reporting across all supported languages. It requires a case in every supported language for every model and two distinct reviewer labels per case. The operator verifies that these labels belong to independent experts. Cases may include measured `provider_latency_ms` and `billed_usd`. Missing measurements appear as zero samples and a null median. Store the dataset, index, packets and raw judgments outside Git. Hold onto the original dataset through review. A different answer, evidence, language or model requires a fresh packet.

Synthetic fixtures can verify the workflow. Expert acceptance and model performance require independently judged samples from the target model and supported languages.
