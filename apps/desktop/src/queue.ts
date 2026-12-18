export type Command = "status" | "choose_folder" | "scan" | "pause" | "resume" | "revoke";

export interface Snapshot {
  granted: boolean;
  grant: string | null;
  paused: boolean;
  pending: number;
  failed: number;
  latest: { rounds: number; highlights: number } | null;
  added: number | null;
  cancelled: boolean;
}

export interface Confirmation {
  presented: string | null;
  current: string | null;
}

function needsGrant(command: Command): boolean {
  return command === "scan" || command === "pause" || command === "resume" || command === "revoke";
}

export function createQueueActions(
  invoke: (command: Command, args?: { grant: string }) => Promise<Snapshot>,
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
      const mayInterrupt = current === "scan" && (command === "pause" || command === "revoke");
      if ((current && !mayInterrupt) || (scanRunning && command === "scan")) return;

      const request = ++revision;
      current = command;
      if (command === "scan") scanRunning = true;
      handlers.start();
      try {
        const grant = confirmation?.presented;
        if (needsGrant(command) && (!grant || grant !== confirmation?.current)) {
          throw new Error("The requested grant is no longer displayed");
        }
        const result = await invoke(command, needsGrant(command) && grant ? { grant } : undefined);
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
        if (command === "scan") {
          scanRunning = false;
          handlers.endScan();
        }
      }
    },
  };
}
