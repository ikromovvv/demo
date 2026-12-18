# Parser accuracy evidence

Run the benchmark locally with demos you are entitled to use. Keep the demos and truth files outside the repository. Ask a reviewer to label metrics from the scoreboard and identify highlights from the match. Record the SHA-256 of the demo the reviewer used. Keep the benchmark folder unchanged while the command runs.

Place one `*.truth.json` file per demo in the same folder. For example:

```json
{
  "demo": "sample.dem",
  "expected_sha256": "<64 hexadecimal characters>",
  "source": "faceit",
  "players": {"76561198000000001": {"kills": 20, "deaths": 12, "adr": 84.1}},
  "reviewed_highlight_types": ["ace", "clutch"],
  "highlights": [{"type": "ace", "round": 5, "player": "76561198000000001"}]
}
```

Choose `faceit`, `premier`, `competitive` or `other` for the recorded source. Use only a filename for `demo`. Each truth file is limited to 1 MiB. Include a highlight type only after reviewing all instances of that type in the match. A reviewed type with no positive labels can still reveal false positives. Include only reviewed metrics.

```sh
python -m demolens_parser benchmark /path/to/private-corpus --summary
```

The command validates all demo digests and rejects duplicate demos before invoking the parser. It also rejects repeated labels for the same player and metric or the same highlight, including labels entered under both a nickname and a Steam ID. Successful output contains aggregate counts, accuracy, reviewed sources and parser versions. Stats and utility accuracy use the number of labeled checks as the denominator. Highlight precision and recall pool true positives, false positives and false negatives. A metric with no applicable denominator is reported as `null`. Demos with no reviewed highlights contribute no highlight checks. Publish only successful aggregate standard output. Keep standard error local because the underlying parser can emit diagnostic details.

A recorded digest confirms which demo was labeled. The reviewer establishes the quality and independence of the labels. Use the source breakdown to check coverage before comparing runs. The existing `benchmark` command without `--summary` still prints the detailed private report, which can help diagnose a failed check. Keep that report local.

## Wallbang and no-scope events

For a demo where you checked every wallbang or no-scope, opt in to scoring individual kills by adding these fields to the truth file.

```json
{
  "reviewed_highlight_event_types": ["wallbang", "noscope"],
  "highlight_events": [
    {"type": "wallbang", "round": 5, "player": "76561198000000001", "tick": 18042},
    {"type": "wallbang", "round": 5, "player": "76561198000000001", "tick": 18077}
  ]
}
```

Record the exact kill tick from the demo. Leave an event type out of the reviewed list until the entire demo has been checked for that type. The example indicates that no no-scopes were found during review. If multiple verified kills share the same type, round, player and tick, add `"count"` with the verified number to a single label. The default count is one. Use the roster Steam ID if a nickname is ambiguous.

The matcher uses exact type, round, player and tick and compares counts at each tick. Each detection for a reviewed type with missing or invalid kill-tick evidence counts as a false positive. Any label without a matching detection counts as a false negative. The private report lists missed and extra events by type as `[round, player, tick, count]` and shows the count of detections with unusable evidence separately.

The `--summary` output includes `highlight_event_by_type` when at least one demo includes an event review. It shows pooled true positives, false positives, false negatives, precision, recall and the number of reviewed demos for each type, both overall and by source. The summary omits individual events, ticks and identities. Keep `highlights` and `reviewed_highlight_types` for round-level scoring, which is calculated independently. Both forms of review can appear in the same truth file.
