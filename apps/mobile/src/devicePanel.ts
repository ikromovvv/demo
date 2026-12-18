import { ApiError, type Api } from "./api.ts";
import { createLiveRefresh } from "./liveRefresh.ts";

export interface LinkedDevice {
  id: number;
  name: string;
  os: string;
  version: string;
  last_seen: string | null;
}

export interface DeviceSnapshot {
  devices: LinkedDevice[] | null;
  pending: number | null;
  loadFailed: boolean;
  revokeFailed: boolean;
  approval: "idle" | "pending" | "approved" | "rejected" | "limited" | "unknown";
}

const ONLINE_WINDOW = 90_000;

export function normalizeDeviceCode(value: string): string | null {
  const match = /^([BCDFGHJKLMNPQRSTVWXZ23456789]{4})\s*-?\s*([BCDFGHJKLMNPQRSTVWXZ23456789]{4})$/i.exec(value.trim());
  return match ? `${match[1]}-${match[2]}`.toUpperCase() : null;
}

export function deviceOnline(device: LinkedDevice, now: number) {
  return device.last_seen !== null && Date.parse(device.last_seen) + ONLINE_WINDOW > now;
}

export function nextDeviceExpiry(devices: LinkedDevice[], now: number): number | null {
  let expiry = Infinity;
  for (const device of devices) {
    if (device.last_seen === null) continue;
    const end = Date.parse(device.last_seen) + ONLINE_WINDOW;
    if (end > now) expiry = Math.min(expiry, end);
  }
  return Number.isFinite(expiry) ? expiry : null;
}

export function createDevicePanel(
  api: Pick<Api, "token" | "isCurrentToken" | "call">,
  onChange: (snapshot: DeviceSnapshot) => void,
  timeoutMs = 15_000,
) {
  const token = api.token;
  let closed = false;
  let revision = 0;
  let cancelRevoke: (() => void) | undefined;
  let cancelApprove: (() => void) | undefined;
  let snapshot: DeviceSnapshot = { devices: null, pending: null, loadFailed: false, revokeFailed: false, approval: "idle" };
  const current = () => !closed && api.isCurrentToken(token);
  const update = (patch: Partial<DeviceSnapshot>) => {
    snapshot = { ...snapshot, ...patch };
    onChange(snapshot);
  };

  const reads = createLiveRefresh(async (signal) => {
    const version = revision;
    const { results } = await api.call<{ results: LinkedDevice[] }>("/auth/devices", undefined, "GET", signal);
    return { version, results };
  }, current, {
    timeoutMs,
    accept: ({ version, results }) => {
      if (version === revision) update({ devices: results, loadFailed: false });
    },
    reject: () => update({ loadFailed: true }),
  });

  return {
    refresh() {
      if (current()) reads.refresh(true);
    },
    async approve(value: string) {
      const code = normalizeDeviceCode(value);
      if (!code || !current() || snapshot.approval === "pending" || snapshot.pending !== null) return;
      update({ approval: "pending" });
      const controller = new AbortController();
      let timer: ReturnType<typeof setTimeout> | undefined;
      const deadline = new Promise<never>((_, reject) => {
        cancelApprove = () => {
          reject(new Error("Device approval interrupted"));
          controller.abort();
        };
        timer = setTimeout(cancelApprove, timeoutMs);
      });
      try {
        const result = await Promise.race([
          api.call<{ name: string; os: string }>("/auth/device/approve", { code }, "POST", controller.signal),
          deadline,
        ]);
        if (!current()) return;
        if (controller.signal.aborted) throw new Error("Device approval interrupted");
        revision++;
        update({ approval: result && typeof result.name === "string" && typeof result.os === "string" ? "approved" : "unknown" });
        reads.refresh(true);
      } catch (error) {
        if (!current()) return;
        const approval = error instanceof ApiError && error.status === 400 ? "rejected"
          : error instanceof ApiError && error.status === 429 ? "limited" : "unknown";
        update({ approval });
        if (approval === "unknown") reads.refresh(true);
      } finally {
        clearTimeout(timer);
        cancelApprove = undefined;
      }
    },
    cancelApproval() {
      cancelApprove?.();
    },
    async revoke(id: number) {
      if (!current() || snapshot.approval === "pending" || snapshot.pending !== null || !snapshot.devices?.some((device) => device.id === id)) return;
      update({ pending: id, revokeFailed: false });
      const controller = new AbortController();
      let timer: ReturnType<typeof setTimeout> | undefined;
      const deadline = new Promise<never>((_, reject) => {
        cancelRevoke = () => {
          reject(new Error("Device revocation interrupted"));
          controller.abort();
        };
        timer = setTimeout(cancelRevoke, timeoutMs);
      });
      try {
        await Promise.race([api.call<null>(`/auth/devices/${id}`, undefined, "DELETE", controller.signal), deadline]);
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) {
          if (current()) update({ pending: null, revokeFailed: true });
          return;
        }
      } finally {
        clearTimeout(timer);
        cancelRevoke = undefined;
      }
      if (!current()) return;
      revision++;
      update({ pending: null, devices: snapshot.devices?.filter((device) => device.id !== id) ?? [] });
      reads.refresh(true);
    },
    close() {
      closed = true;
      reads.close();
      cancelRevoke?.();
      cancelApprove?.();
    },
  };
}
