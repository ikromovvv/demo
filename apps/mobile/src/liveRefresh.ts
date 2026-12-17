/** Serialize reads and keep at most one follow-up when events arrive during a read. */
export function createLiveRefresh<T>(
  read: (signal: AbortSignal) => Promise<T>,
  current: () => boolean,
  {
    accept, reject, timeoutMs = 15_000,
  }: { accept: (data: T) => void; reject?: (error: unknown) => void; timeoutMs?: number },
) {
  let closed = false;
  let running = false;
  let pending: boolean | undefined;
  let interrupt: (() => void) | undefined;
  const active = () => !closed && current();

  async function run(showError: boolean) {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const deadline = new Promise<never>((_, fail) => {
      interrupt = () => {
        fail(new Error("Refresh interrupted"));
        controller.abort();
      };
      timer = setTimeout(interrupt, timeoutMs);
    });
    try {
      const data = await Promise.race([read(controller.signal), deadline]);
      if (active() && !controller.signal.aborted) accept(data);
    } catch (error) {
      if (showError && active()) reject?.(error);
    } finally {
      clearTimeout(timer);
      interrupt = undefined;
    }
  }

  async function drain() {
    try {
      while (pending !== undefined && active()) {
        const showError = pending;
        pending = undefined;
        await run(showError);
      }
    } finally {
      running = false;
    }
  }

  const refresh = (showError = false) => {
    if (!active()) return;
    pending = (pending ?? false) || showError;
    if (running) return;
    running = true;
    // Also combine neighboring socket hints before starting the first read.
    void Promise.resolve().then(drain);
  };

  return {
    refresh,
    close() {
      closed = true;
      interrupt?.();
    },
  };
}
