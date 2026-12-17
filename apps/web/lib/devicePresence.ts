const ONLINE_WINDOW_MS = 90_000;
export const DEVICE_FALLBACK_MS = 20_000;

export function deviceOnline(lastSeen: string | null, now: number): boolean {
  return lastSeen !== null && Date.parse(lastSeen) + ONLINE_WINDOW_MS > now;
}

/** Wake at the first online device's expiry, without fetching a new device list. */
export function nextDeviceExpiry(devices: { last_seen: string | null }[], now: number): number | null {
  let next = Infinity;
  for (const { last_seen } of devices) {
    if (last_seen === null) continue;
    const expiry = Date.parse(last_seen) + ONLINE_WINDOW_MS;
    if (expiry > now && expiry < next) next = expiry;
  }
  return next === Infinity ? null : next;
}

export function devicePollDelay(devices: { last_seen: string | null }[], now: number, live: boolean): number {
  if (!live) return DEVICE_FALLBACK_MS;
  // A quiet agent can heartbeat every 60 seconds without sending a hint.
  // A 25-second read interval leaves margin before the 90-second expiry.
  return devices.some(({ last_seen }) => deviceOnline(last_seen, now)) ? 25_000 : 60_000;
}

/** Reject reads started before an agent mutation or under a different session. */
export function deviceReads(token: string, readToken: () => string | null) {
  let revision = 0;
  let closed = false;
  const current = () => !closed && readToken() === token;
  return {
    current,
    capture() {
      const version = revision;
      return () => current() && version === revision;
    },
    invalidate() { revision++; },
    close() { closed = true; },
  };
}
