# Optional heatmap worker

This is a one-shot subprocess for PostgreSQL cold reads. The API checks access to the match before looking in the cache. It caches results for 120 seconds with a key derived from the position version, rosters and filters.

The helper decodes one round at a time. It computes bounds from every position and keeps only selected live XY coordinates for the final grid.

Build on the target architecture with `go build -trimpath -o /path/to/demolens-heatmap .`. Set `HEATMAP_GO_BINARY` to the absolute path of that trusted, read-only executable in the API service environment. Keep the binary outside writable media directories. Restart the API workers. Leave the variable unset to use Python only.

The API tries Go on roughly 2–16 MiB position payloads. Each API process can have one helper running at once. It uses one Go scheduler thread, a 64 MiB soft runtime memory target and a 1.5 second subprocess timeout. The target is not a hard memory limit. Reserve headroom for PostgreSQL, Redis, the Python worker and request buffers. Saturation, invalid output or helper failure triggers Python fallback. Check memory under concurrent load before enabling the helper on a small server.

Run `go test ./...` and `go vet ./...`. To compare against Python, set `HEATMAP_TEST_GO_BINARY` to the compiled path and run `python manage.py test matches.test_heatmap` from the API with an isolated PostgreSQL database. Clear the deployment variable and restart workers to roll back. Neither a daemon nor a new network listener is needed.
