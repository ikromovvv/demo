import { ApiError, type Api, type ConnectedApp } from "../api.ts";
import type { Key } from "../i18n.ts";
import { createLiveRefresh } from "../liveRefresh.ts";

const path = "/auth/connected-apps";

export type ConnectedAppsSnapshot = {
  apps: ConnectedApp[] | null;
  pending: number | null;
  loadFailed: boolean;
  revokeFailed: boolean;
};

const scopeLabels = new Map<string, Key>([
  ["profile:read", "appsScopeProfile"],
  ["matches:read", "appsScopeMatches"],
  ["stats:read", "appsScopeStats"],
]);

export function connectedScopeLabel(scope: string, translate: (key: Key) => string) {
  const label = scopeLabels.get(scope);
  return label ? translate(label) : scope;
}

export function connectedAppDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) ? date : null;
}

export function createConnectedApps(
  api: Pick<Api, "token" | "isCurrentToken" | "call">,
  onChange: (snapshot: ConnectedAppsSnapshot) => void,
  timeoutMs = 15_000,
) {
  const token = api.token;
  let closed = false;
  let revision = 0;
  let interruptRevoke: (() => void) | undefined;
  let snapshot: ConnectedAppsSnapshot = { apps: null, pending: null, loadFailed: false, revokeFailed: false };
  const current = () => !closed && api.isCurrentToken(token);
  const update = (patch: Partial<ConnectedAppsSnapshot>) => {
    snapshot = { ...snapshot, ...patch };
    onChange(snapshot);
  };
  const reads = createLiveRefresh(async (signal) => {
    const version = revision;
    const { results } = await api.call<{ results: ConnectedApp[] }>(path, undefined, "GET", signal);
    if (!Array.isArray(results)) throw new Error("Missing connected app list");
    return { version, results };
  }, current, {
    timeoutMs,
    accept: ({ version, results }) => {
      if (version === revision) update({ apps: results, loadFailed: false });
    },
    reject: () => update({ loadFailed: true }),
  });

  return {
    refresh() {
      if (!current() || snapshot.pending !== null) return;
      if (snapshot.loadFailed) update({ loadFailed: false });
      reads.refresh(true);
    },
    async revoke(id: number) {
      if (!current() || snapshot.pending !== null || !snapshot.apps?.some((app) => app.app_id === id)) return;
      update({ pending: id, revokeFailed: false });
      const controller = new AbortController();
      let timer: ReturnType<typeof setTimeout> | undefined;
      const deadline = new Promise<never>((_, reject) => {
        interruptRevoke = () => {
          reject(new Error("Disconnect interrupted"));
          controller.abort();
        };
        timer = setTimeout(interruptRevoke, timeoutMs);
      });
      try {
        await Promise.race([api.call<null>(`${path}/${id}`, undefined, "DELETE", controller.signal), deadline]);
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) {
          if (current()) update({ pending: null, revokeFailed: true });
          return;
        }
      } finally {
        clearTimeout(timer);
        interruptRevoke = undefined;
      }
      if (!current()) return;
      revision++;
      update({ pending: null, apps: snapshot.apps?.filter((app) => app.app_id !== id) ?? [] });
      reads.refresh(true);
    },
    close() {
      closed = true;
      reads.close();
      interruptRevoke?.();
    },
  };
}
