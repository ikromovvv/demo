export type AlertRead = { all: true } | { read: [number] };

export function notificationMatch(url: string | null): number | null {
  const match = /^\/matches\/([1-9][0-9]*)$/.exec(url ?? "");
  if (!match || match[0] !== url) return null;
  const id = Number(match[1]);
  return Number.isSafeInteger(id) ? id : null;
}

export function createAlertReadAction(
  write: (selection: AlertRead, signal: AbortSignal) => Promise<unknown>,
  isCurrent: (signal: AbortSignal) => boolean,
  timeoutMs = 15_000,
) {
  let active: AbortController | null = null;

  return {
    cancel() {
      active?.abort();
      active = null;
    },
    async run(selection: AlertRead, {
      start, success, fail,
    }: {
      start: () => void;
      success: (unread: number) => void;
      fail: () => void;
    }) {
      if (active) return;
      const controller = new AbortController();
      if (!isCurrent(controller.signal)) return;
      active = controller;
      start();
      let stop!: () => void;
      const stopped = new Promise<null>((resolve) => { stop = () => resolve(null); });
      controller.signal.addEventListener("abort", stop, { once: true });
      const timeout = setTimeout(stop, timeoutMs);
      let unread: number | null = null;
      try {
        const result = await Promise.race([write(selection, controller.signal), stopped]);
        if (result && typeof result === "object" && "unread" in result
          && typeof result.unread === "number" && Number.isSafeInteger(result.unread) && result.unread >= 0) {
          unread = result.unread;
        }
      } catch {
        // Network failures share the retry path with malformed or timed-out responses.
      } finally {
        clearTimeout(timeout);
        controller.signal.removeEventListener("abort", stop);
        if (active === controller) active = null;
      }
      const current = isCurrent(controller.signal);
      if (unread === null) {
        controller.abort();
        if (current) fail();
      } else if (current) {
        success(unread);
      }
    },
  };
}
