# Live updates in the web app

The web app uses one WebSocket per visible signed-in tab for the notification bell, pending demos, render queue and linked devices. The socket only signals that a list may have changed. The browser retrieves data using the existing authenticated REST endpoints. Parser claims, failures and completed analysis target upload owners. Creating or reading a notification targets its recipient.

## Render and device updates

- A `clips` hint targets the requester after a committed queue, retry, claim, release, failure, completion or expiry. No footage, player names or per-frame progress travels over the socket. The active queue rechecks REST every 30 seconds while connected and every four seconds on fallback. Bulk stale-job recovery relies on that check.
- A `devices` hint targets the owner on pairing, revocation, changes in status, version or OS, first contact and recovery after at least 90 seconds. Routine telemetry and lease renewals are silent. A valid job keepalive also refreshes the linked agent's last contact during long renders. Settings checks every 25 seconds with an online agent, every 60 seconds if all are offline and every 20 seconds on fallback.

## Staging setup

1. Keep `REALTIME_ENABLED=0` during the API and worker upgrade. Install the API requirements under Python 3.12. Leave the ordinary HTTP API on WSGI. The relay runs separately on loopback.
2. Set the same private `REDIS_URL` and deployment-specific `REALTIME_CHANNEL` for API, workers and relay. Redis must support GETDEL. Different Redis database numbers share publish/subscribe channels, so assign a distinct channel to each deployment. Set `FRONTEND_URL` to the exact trusted browser origin including any nonstandard port. Exclude WebSocket frames and ticket response bodies from logs.
3. Enable `REALTIME_ENABLED=1` for the relay and run the following command from `services/core-api` in the API virtual environment. Start with one process and measure resident memory and reconnect load before increasing limits.

```sh
python -m config.live_server --port 8001 --connection-limit 256
```

4. Add this exact location inside the HTTPS server block on the same host as the relay. Keep the ticket POST and all other API requests on the normal WSGI route. Apply the site's handshake rate limit and validate the proxy configuration before reload. The example assumes the proxy and relay share loopback.

```nginx
location = /api/v1/live/ws {
    proxy_pass http://127.0.0.1:8001;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header Authorization "";
    proxy_set_header Cookie "";
    proxy_read_timeout 60s;
    proxy_buffering off;
    access_log off;
}
```

5. Enable the flag on staging API and workers. Reload a tab that previously received a disabled response. Check with two different accounts. Only the uploader should receive the demo hint unless another account also uploaded the same demo. Confirm a new notification refreshes only its recipient's bell. Check marking it read in a second tab. Run a render for more than 90 seconds and check the linked agent stays online. Stop the agent, wait for expiry, restart it and revoke the device. Verify that only the requester receives render changes and only the linked owner receives device changes. No IDs, text or player details should travel in server frames.

## Verification and rollback

The browser requests a 30-second single-use ticket using its current login session. It sends the ticket in the first frame within five seconds of connecting. Legacy token clients continue polling. The relay checks active sessions in batches every 15 seconds and closes sockets after five minutes. The connection limit includes sockets awaiting tickets. At most eight authenticated connections per user are allowed per relay.

Check rejected origins, ticket replay, revocation, a hidden tab, reconnect and Redis recovery. During a relay outage confirm REST still refreshes. A shared Redis outage may also disrupt ordinary API throttling and background processing. Watch API throttling, subscriber failures, database latency, relay RSS and open connections. Measure reconnects and missed updates at the intended concurrency before rollout.

To roll back, disable the flag on the API and workers, restart those processes, then stop the relay and remove the proxy route. Confirm the browser resumes REST polling. No database migration or replay of events is required. Notifications and demo state remain in PostgreSQL.
