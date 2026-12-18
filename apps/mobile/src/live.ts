import type { Api } from "./api.ts";
import { serverAddress } from "./logic.ts";

export type LiveTopic = "demos" | "notifications" | "clips" | "devices";
type Listener = () => void;
type Socket = Pick<WebSocket, "onopen" | "onmessage" | "onclose" | "onerror" | "close" | "send">;
type Timer = ReturnType<typeof setTimeout>;
type Attempt = { controller: AbortController; socket?: Socket; timeout?: Timer };

const subscriptions = new WeakMap<Api, Map<LiveTopic, Set<Listener>>>();

export function subscribeLive(api: Api, kind: LiveTopic, refresh: Listener): () => void {
  let topics = subscriptions.get(api);
  if (!topics) subscriptions.set(api, topics = new Map());
  let listeners = topics.get(kind);
  if (!listeners) topics.set(kind, listeners = new Set());
  listeners.add(refresh);
  return () => {
    listeners.delete(refresh);
    if (!listeners.size && topics.get(kind) === listeners) topics.delete(kind);
  };
}

export function refreshNotifications(api: Api, token: string | null) {
  if (!api.isCurrentToken(token)) return;
  for (const refresh of subscriptions.get(api)?.get("notifications") ?? []) refresh();
}

/** Api.base has already passed serverAddress. The relay shares its API prefix. */
export function liveSocketUrl(base: string): string {
  return base.replace(/^http/, "ws") + "/live/ws";
}

export function liveOrigin(base: string, configured: string | undefined): string | null {
  if (!configured?.trim()) return canonicalOrigin(base);
  // Accept an origin only. serverAddress also restricts insecure transport to local development.
  const value = configured.trim();
  if (!/^https?:\/\/[^/?#\\\s]+\/?$/i.test(value)) return null;
  return canonicalOrigin(serverAddress(value.toLowerCase()).base);
}

function canonicalOrigin(base?: string): string | null {
  const origin = base?.match(/^https?:\/\/[^/]+/)?.[0];
  if (!origin) return null;
  return origin.startsWith("https:") ? origin.replace(/:443$/, "") : origin.replace(/:80$/, "");
}

interface LiveOptions {
  connect: () => Socket;
  isCurrent?: () => boolean;
  schedule?: typeof setTimeout;
  cancel?: typeof clearTimeout;
  random?: () => number;
  now?: () => number;
}

const topics: readonly LiveTopic[] = ["demos", "notifications", "clips", "devices"];

export function createLiveSession(api: Api, token: string, {
  connect, isCurrent = () => true, schedule = setTimeout, cancel = clearTimeout, random = Math.random, now = Date.now,
}: LiveOptions) {
  let foreground = false;
  let disposed = false;
  let disabled = false;
  let failures = 0;
  let retryAt = 0;
  let retry: Timer | undefined;
  let active: Attempt | undefined;

  const current = () => !disposed && foreground && api.isCurrentToken(token) && isCurrent();

  const notify = (event: LiveTopic | "ready") => {
    const listeners = subscriptions.get(api);
    if (!listeners) return;
    const refresh = event === "ready"
      ? new Set([...listeners.values()].flatMap((registered) => [...registered]))
      : listeners.get(event);
    refresh?.forEach((listener) => { if (current()) listener(); });
  };

  function stop() {
    cancel(retry);
    retry = undefined;
    const previous = active;
    active = undefined;
    if (!previous) return;
    cancel(previous.timeout);
    previous.controller.abort();
    const socket = previous.socket;
    if (!socket) return;
    socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null;
    socket.close();
  }

  function start() {
    if (!current() || disabled || active || retry !== undefined) return;
    const delay = retryAt - now();
    if (delay > 0) {
      retry = schedule(() => { retry = undefined; start(); }, delay);
      return;
    }
    const attempt: Attempt = { controller: new AbortController() };
    active = attempt;
    const valid = () => active === attempt && current();
    let authenticated = false;
    let sent = false;
    let connectedAt = 0;
    const failed = (error?: unknown) => {
      if (!valid()) return;
      stop();
      const status = (error as { status?: number } | undefined)?.status;
      if (status === 401 || status === 403 || status === 404) {
        disabled = true;
        return;
      }
      if (authenticated && now() - connectedAt >= 15_000) failures = 0;
      const delay = 4_000 * 2 ** Math.min(failures++, 4) * (1 + random() * 0.2);
      retryAt = now() + Math.max(status === 429 ? 60_000 : 0, delay);
      start();
    };

    attempt.timeout = schedule(failed, 12_000);
    void api.call<{ enabled?: boolean; ticket?: string }>("/live/ticket", {}, "POST", attempt.controller.signal).then((result) => {
      if (!valid()) return;
      if (result?.enabled === false) {
        disabled = true;
        stop();
        return;
      }
      const ticket = result?.ticket;
      if (result?.enabled !== true || typeof ticket !== "string" || !/^[A-Za-z0-9_-]{43}$/.test(ticket)) {
        failed();
        return;
      }
      const socket = connect();
      attempt.socket = socket;
      socket.onopen = () => {
        if (!valid() || sent) return;
        sent = true;
        try { socket.send(JSON.stringify({ ticket })); } catch { failed(); }
      };
      socket.onmessage = ({ data }) => {
        if (!valid() || !sent || typeof data !== "string" || data.length > 64) return;
        let event: unknown;
        try { event = (JSON.parse(data) as { type?: unknown } | null)?.type; } catch { return; }
        if (event === "ready" && !authenticated) {
          cancel(attempt.timeout);
          authenticated = true;
          connectedAt = now();
          notify("ready");
        } else if (authenticated && topics.includes(event as LiveTopic)) {
          notify(event as LiveTopic);
        }
      };
      socket.onerror = () => failed();
      socket.onclose = () => failed();
    }).catch(failed);
  }

  return {
    setForeground(visible: boolean) {
      if (disposed || visible === foreground) return;
      foreground = visible;
      if (visible) start();
      else stop();
    },
    dispose() {
      disposed = true;
      stop();
    },
  };
}

/** Refresh the bell without making overlapping reads or waiting indefinitely on a hung fetch. */
export function createNotificationBadgeRefresh(
  api: Api,
  current: () => boolean,
  show: (unread: number) => void,
  schedule = setTimeout,
  cancel = clearTimeout,
) {
  let request: { controller: AbortController; timeout: Timer } | undefined;
  let dirty = false;

  function refresh() {
    if (!current()) return;
    if (request) { dirty = true; return; }
    const controller = new AbortController();
    const attempt = { controller, timeout: schedule(() => {
      controller.abort();
      finish();
    }, 12_000) };
    request = attempt;

    function finish() {
      if (request !== attempt) return;
      cancel(attempt.timeout);
      request = undefined;
      if (dirty) { dirty = false; refresh(); }
    }

    void api.notifications(controller.signal).then((result) => {
      if (request === attempt && !controller.signal.aborted && current()) show(result.unread);
    }).catch(() => {}).finally(finish);
  }

  return {
    refresh,
    reset() {
      const previous = request;
      request = undefined;
      dirty = false;
      if (previous) {
        cancel(previous.timeout);
        previous.controller.abort();
      }
    },
  };
}
