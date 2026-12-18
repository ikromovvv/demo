/** Automatic retries only apply to idempotent reads for the same signed-in account. */
export function playbackDelay(status: number, failures: number, retryAfter = 0) {
  if (failures >= 2 || (status >= 400 && status < 500 && status !== 429)) return null;
  if (status === 429) return Math.min(3600, Math.max(1, retryAfter || 60)) * 1000;
  return failures ? 3000 : 700;
}

export function nextPollMs(rendering: boolean, unchanged: number) {
  return Math.min(60000, (rendering ? 8000 : 15000) * 2 ** Math.min(3, unchanged));
}
