import type { Demo } from "./api.ts";

export const demoStates = {
  waiting: { key: "upWaiting", terminal: false },
  downloaded: { key: "upDownloaded", terminal: false },
  parsing: { key: "parsing", terminal: false },
  analyzed: { key: "uploaded", terminal: true },
  rendering: { key: "upRendering", terminal: false },
  ready: { key: "upReady", terminal: true },
  failed: { key: "upFailed", terminal: true },
  unavailable: { key: "upUnavailable", terminal: true },
  needs_attention: { key: "upNeedsAttention", terminal: true },
} as const;

export function demoState(demo: Demo) {
  if (!Number.isInteger(demo?.id) || !Object.hasOwn(demoStates, demo.status)) throw new Error("Invalid demo status response");
  return demoStates[demo.status as keyof typeof demoStates];
}

export async function waitForDemo(
  initial: Demo,
  read: (id: number, signal: AbortSignal) => Promise<Demo>,
  show: (demo: Demo) => void,
  timeoutMs = 180_000,
  intervalMs = 2_000,
): Promise<Demo | null> {
  if (demoState(initial).terminal) return initial;
  const controller = new AbortController();
  let timeout: ReturnType<typeof setTimeout> | undefined;
  const deadline = new Promise<null>((resolve) => {
    timeout = setTimeout(() => {
      resolve(null);
      controller.abort();
    }, timeoutMs);
  });
  const poll = async () => {
    let demo = initial;
    while (!controller.signal.aborted) {
      show(demo);
      await new Promise<void>((resolve) => {
        const interval = setTimeout(() => {
          controller.signal.removeEventListener("abort", cancel);
          resolve();
        }, intervalMs);
        const cancel = () => { clearTimeout(interval); resolve(); };
        controller.signal.addEventListener("abort", cancel, { once: true });
      });
      if (controller.signal.aborted) return null;
      demo = await read(initial.id, controller.signal);
      if (demoState(demo).terminal) return demo;
    }
    return null;
  };
  try {
    return await Promise.race([deadline, poll()]);
  } finally {
    clearTimeout(timeout);
  }
}
