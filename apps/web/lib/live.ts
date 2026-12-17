import { API_URL, SESSION_CHANGED, TOKEN_KEY, call, getToken } from "./api.ts";

type LiveTopic = "demos" | "notifications" | "clips" | "devices";
type LiveEvent = "ready" | "disconnected" | LiveTopic;
type Listener = (event: LiveEvent) => void;
type Socket = Pick<WebSocket, "onopen" | "onmessage" | "onclose" | "onerror" | "close" | "send">;
type Attempt = { controller: AbortController; socket?: Socket; timeout?: ReturnType<typeof setTimeout> };
type Ticket = { enabled: false } | { enabled: true; ticket: string };

interface LiveIO {
  token: () => string | null;
  visible: () => boolean;
  ticket: (signal: AbortSignal) => Promise<Ticket>;
  connect: () => Socket;
  random: () => number;
}

export function liveSocketUrl(api: string, page: string) {
  const target = new URL(api, page);
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(target.hostname);
  if (target.protocol !== "https:" && !(local && target.protocol === "http:")) throw new Error("Live updates require HTTPS");
  return new URL("/api/v1/live/ws", target.origin).href.replace(/^http/, "ws");
}

export function createLiveConnection(io: LiveIO) {
  const listeners = new Set<Listener>();
  let session: string | null = null;
  let disabled = false;
  let ready = false;
  let failures = 0;
  let retryAt = 0;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let active: Attempt | undefined;
  let connectedAt = 0;

  const emit = (event: LiveEvent) => listeners.forEach((listener) => listener(event));

  function stop() {
    clearTimeout(retry);
    retry = undefined;
    const previous = active;
    active = undefined;
    if (previous) {
      clearTimeout(previous.timeout);
      previous.controller.abort();
      previous.socket?.close();
    }
    if (ready) {
      ready = false;
      emit("disconnected");
    }
  }

  function sync() {
    const token = io.token();
    if (token !== session) {
      stop();
      session = token;
      disabled = false;
      failures = retryAt = 0;
    }
    if (!token || !listeners.size || !io.visible()) {
      stop();
      return;
    }
    if (disabled || active || retry !== undefined) return;
    const delay = retryAt - Date.now();
    if (delay > 0) {
      retry = setTimeout(() => {
        retry = undefined;
        sync();
      }, delay);
      return;
    }

    const attempt: Attempt = { controller: new AbortController() };
    active = attempt;
    const current = () => active === attempt && io.token() === token && io.visible();
    const failed = (error?: unknown) => {
      if (!current()) return;
      const failure = error as { status?: number; retryAfter?: number } | undefined;
      if (ready && Date.now() - connectedAt >= 15_000) failures = 0;
      const interval = Math.min(120_000, 4000 * 2 ** Math.min(failures++, 5));
      const retryAfter = failure?.status === 429 ? Math.max(60, failure.retryAfter || 0) * 1000 : 0;
      retryAt = Date.now() + Math.max(retryAfter, interval * (0.8 + io.random() * 0.2));
      if (failure?.status === 401 || failure?.status === 403 || failure?.status === 404) disabled = true;
      stop();
      sync();
    };
    attempt.timeout = setTimeout(failed, 12_000);
    void io.ticket(attempt.controller.signal).then((response) => {
      if (!current()) return;
      if (response?.enabled === false) {
        disabled = true;
        stop();
        return;
      }
      if (response?.enabled !== true || typeof response.ticket !== "string" || !/^[a-zA-Z0-9_-]{43}$/.test(response.ticket)) {
        failed();
        return;
      }
      const socket = io.connect();
      attempt.socket = socket;
      socket.onopen = () => {
        if (!current()) return;
        try { socket.send(JSON.stringify({ ticket: response.ticket })); } catch { failed(); }
      };
      socket.onmessage = ({ data }) => {
        if (!current()) return;
        if (typeof data !== "string" || data.length > 64) return;
        let event: { type?: string } | null;
        try { event = JSON.parse(data); } catch { return; }
        if (event?.type === "ready" && !ready) {
          clearTimeout(attempt.timeout);
          connectedAt = Date.now();
          ready = true;
          emit("ready");
        } else if (ready && (event?.type === "demos" || event?.type === "notifications" || event?.type === "clips" || event?.type === "devices")) {
          emit(event.type);
        }
      };
      socket.onclose = () => failed();
      socket.onerror = () => failed();
    }).catch(failed);
  }

  return {
    sync,
    subscribe(listener: Listener) {
      listeners.add(listener);
      if (ready) listener("ready");
      sync();
      return () => {
        listeners.delete(listener);
        if (!listeners.size) stop();
      };
    },
  };
}

const live = createLiveConnection({
  token: getToken,
  visible: () => !document.hidden && navigator.onLine,
  ticket: (signal) => call("/live/ticket", { method: "POST", signal, cache: "no-store", redirect: "error" }),
  connect: () => new WebSocket(liveSocketUrl(API_URL, window.location.href)),
  random: Math.random,
});

let subscribers = 0;
const onStorage = (event: StorageEvent) => {
  if (event.key === TOKEN_KEY || event.key === null) live.sync();
};

export function subscribeLive(listener: Listener) {
  if (++subscribers === 1) {
    document.addEventListener("visibilitychange", live.sync);
    window.addEventListener("online", live.sync);
    window.addEventListener("offline", live.sync);
    window.addEventListener(SESSION_CHANGED, live.sync);
    window.addEventListener("storage", onStorage);
  }
  const unsubscribe = live.subscribe(listener);
  return () => {
    unsubscribe();
    if (--subscribers === 0) {
      document.removeEventListener("visibilitychange", live.sync);
      window.removeEventListener("online", live.sync);
      window.removeEventListener("offline", live.sync);
      window.removeEventListener(SESSION_CHANGED, live.sync);
      window.removeEventListener("storage", onStorage);
    }
  };
}

interface RefreshOptions {
  visible: () => boolean;
  refresh: (signal: AbortSignal) => Promise<number>;
  fallbackMs: number;
  liveMs: number;
  shouldPoll?: () => boolean;
}

/** One active read. Hints coalesce while busy or waiting on a server rate limit. */
export function createLiveRefresh(options: RefreshOptions) {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let active = false;
  let pending = false;
  let live = false;
  let lastStarted = -Infinity;
  let blockedUntil = 0;
  let delay = options.fallbackMs;

  function schedule(immediate = false) {
    clearTimeout(timer);
    if (controller.signal.aborted || !options.visible() || active) return;
    if (!immediate && options.shouldPoll?.() === false && blockedUntil <= Date.now()) return;
    const wait = Math.max(blockedUntil - Date.now(), lastStarted + 500 - Date.now(), immediate ? 0 : live ? Math.max(delay, options.liveMs) : delay);
    timer = setTimeout(() => { void tick(); }, wait);
  }

  async function tick() {
    if (controller.signal.aborted || !options.visible()) return;
    active = true;
    pending = false;
    lastStarted = Date.now();
    try {
      delay = await options.refresh(controller.signal);
    } catch (error) {
      const failure = error as { status?: number; retryAfter?: number };
      delay = options.fallbackMs;
      if (failure?.status === 429) blockedUntil = Date.now() + Math.max(60, failure.retryAfter || 0) * 1000;
    } finally {
      active = false;
      schedule(pending);
    }
  }

  function wake() {
    pending = true;
    schedule(true);
  }

  return {
    wake,
    onLive(event: LiveEvent, topic: LiveTopic) {
      if (event === "ready" || event === "disconnected") live = event === "ready";
      if (event === "ready" || event === topic || (event === "disconnected" && options.shouldPoll?.() !== false)) wake();
    },
    close() {
      controller.abort();
      clearTimeout(timer);
    },
  };
}
