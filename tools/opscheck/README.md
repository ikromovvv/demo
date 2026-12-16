# Small-server checks

Build with Go 1.23 or later using `go build -o opscheck .`. This is a one-shot client. It connects directly to the local API over loopback, ignores proxy settings and rejects redirects. Do not expose the metrics token in command arguments or public logs.

## Staging

Run `./opscheck -port 8000 -requests 120 -workers 2` to exercise readiness with the database and cache. The JSON summary reports successful latency percentiles in milliseconds. If all requests fail, the percentile fields are null. A failed request gives a nonzero exit status. Repeat with 1, 4 and 8 workers on an isolated server. This probe measures readiness only. Real match parsing, heatmaps and video export need their own measurements.

## Render alerts

Inject `METRICS_TOKEN` from the service secret store. Set `OPERATOR_AGE` and `QUEUE_AGE` to duration strings based on measured staging intervals and the agreed queue delay budget. Schedule the command with the existing monitoring runner.

```sh
./opscheck -port 8000 -max-operator-age "$OPERATOR_AGE" -max-queue-age "$QUEUE_AGE"
```

Route nonzero exits to the on-call system and include stderr. A missing observation can mean a cold cache or no operator. Check the protected gauges and confirm the worker is running before restarting it. Stop scheduling the check to roll back. The tool does not itself contact anyone.
