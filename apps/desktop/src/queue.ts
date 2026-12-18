export type Command = "status" | "choose_folder" | "scan" | "watch_scan" | "retry_failed" | "pause" | "resume" | "revoke";

export const queueProgressFields = ["ready", "delayed", "active", "expired", "done"] as const;

export interface Snapshot {
  granted: boolean;
  grant: string | null;
  paused: boolean;
  pending: number;
  failed: number;
  progress: Record<(typeof queueProgressFields)[number], number>;
  latest: { rounds: number; highlights: number } | null;
  added: number | null;
  cancelled: boolean;
}

export interface Confirmation {
  presented: string | null;
  current: string | null;
  epoch?: number;
}

export function scansFolder(command: Command | null): boolean {
  return command === "scan" || command === "watch_scan" || command === "retry_failed";
}

export function canRetryFailed(snapshot: Snapshot | null): boolean {
  return !!snapshot?.granted && !!snapshot.grant && !snapshot.paused && snapshot.failed > 0;
}

function needsGrant(command: Command): boolean {
  return scansFolder(command) || command === "pause" || command === "resume" || command === "revoke";
}

export function createQueueActions(
  invoke: (command: Command, args?: { grant: string; epoch?: number }) => Promise<Snapshot>,
) {
  let revision = 0;
  let current: Command | null = null;
  let scanRunning = false;

  return {
    async run(
      command: Command,
      handlers: {
        start: () => void;
        success: (snapshot: Snapshot) => void;
        error: (refreshed?: Snapshot | null) => void;
        finish: () => void;
        endScan: () => void;
      },
      confirmation?: Confirmation,
    ) {
      const mayInterrupt = scansFolder(current) && (command === "pause" || command === "revoke");
      if ((current && !mayInterrupt) || (scanRunning && scansFolder(command))) return;

      const request = ++revision;
      current = command;
      if (scansFolder(command)) scanRunning = true;
      handlers.start();
      try {
        const grant = confirmation?.presented;
        if (needsGrant(command) && (!grant || grant !== confirmation?.current)) {
          throw new Error("The requested grant is no longer displayed");
        }
        const epoch = confirmation?.epoch;
        if (command === "watch_scan" && epoch === undefined) {
          throw new Error("The folder watch has no active session");
        }
        const args = needsGrant(command) && grant ? { grant } : undefined;
        const result = await invoke(command, command === "watch_scan" && args ? { ...args, epoch } : args);
        if (request === revision) handlers.success(result);
      } catch {
        if (needsGrant(command)) {
          // A different process may have replaced the grant or already removed it.
          // Keep mutation controls disabled until the current state is known.
          const refreshed = await invoke("status").catch(() => null);
          if (request === revision) handlers.error(refreshed);
        } else if (request === revision) {
          handlers.error();
        }
      } finally {
        if (request === revision) {
          current = null;
          handlers.finish();
        }
        if (scansFolder(command)) {
          scanRunning = false;
          handlers.endScan();
        }
      }
    },
  };
}


export const WATCH_INTERVAL_MS = 10_000;

export function scheduleWatch(
  watchGrant: string | null,
  snapshot: Snapshot | null,
  busy: boolean,
  scan: (grant: string) => void,
) {
  if (!watchGrant || snapshot?.grant !== watchGrant || snapshot.paused || busy) return;
  const timer = setTimeout(() => scan(watchGrant), WATCH_INTERVAL_MS);
  return () => clearTimeout(timer);
}
