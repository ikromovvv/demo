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
