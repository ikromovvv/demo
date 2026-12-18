import { ApiError, type Api, type MatchAppeal, type MatchIntegrity } from "./api.ts";

export function appealMessage(text: string) {
  const message = text.trim();
  const length = Array.from(message).length;
  return length >= 10 && length <= 1000 ? message : null;
}

function isAppeal(value: unknown): value is MatchAppeal {
  if (!value || typeof value !== "object") return false;
  const appeal = value as Partial<MatchAppeal>;
  return typeof appeal.id === "number" && Number.isSafeInteger(appeal.id) && appeal.id > 0
    && (appeal.status === "open" || appeal.status === "accepted" || appeal.status === "rejected")
    && typeof appeal.message === "string" && typeof appeal.decision_note === "string"
    && typeof appeal.created_at === "string"
    && (appeal.decided_at === null || typeof appeal.decided_at === "string");
}

function isIntegrity(value: unknown): value is MatchIntegrity {
  if (!value || typeof value !== "object") return false;
  const result = value as Partial<MatchIntegrity>;
  return (result.status === "ok" || result.status === "held" || result.status === "flagged")
    && typeof result.can_appeal === "boolean"
    && Array.isArray(result.appeals) && result.appeals.every(isAppeal)
    && new Set(result.appeals.map((appeal) => appeal.id)).size === result.appeals.length;
}

export type AppealState = {
  result: MatchIntegrity | null;
  busy: boolean;
  error: "load" | "send" | "unknown" | null;
};

export function createMatchAppeals(
  api: Pick<Api, "token" | "isCurrentToken" | "matchIntegrity" | "openMatchAppeal">,
  matchId: number,
  update: (state: AppealState) => void,
  timeoutMs = 15_000,
) {
  const token = api.token;
  let state: AppealState = { result: null, busy: false, error: null };
  let closed = false;
  let interrupt: (() => void) | undefined;
  let pending: { message: string; previous: Set<number> } | undefined;
  const current = () => !closed && api.isCurrentToken(token);
  const publish = (patch: Partial<AppealState>) => {
    if (!current()) return;
    state = { ...state, ...patch };
    update(state);
  };

  async function request<T>(run: (signal: AbortSignal) => Promise<T>): Promise<T> {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const cancelled = new Promise<never>((_, reject) => {
      interrupt = () => {
        reject(new Error("Match review request timed out or closed"));
        controller.abort();
      };
      timer = setTimeout(interrupt, timeoutMs);
    });
    try {
      return await Promise.race([run(controller.signal), cancelled]);
    } finally {
      clearTimeout(timer);
      interrupt = undefined;
    }
  }

  async function reconcile() {
    if (!current()) return;
    try {
      const result = await request((signal) => api.matchIntegrity(matchId, signal));
      if (!current()) return;
      if (!isIntegrity(result)) throw new Error("Invalid match review response");
      const submission = pending;
      const missing = submission && result.can_appeal
        && !result.appeals.some((appeal) => !submission.previous.has(appeal.id) && appeal.message === submission.message);
      pending = undefined;
      publish({ result, error: missing ? "send" : null });
    } catch (error) {
      if (!current()) return;
      if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
        pending = undefined;
        publish({ result: null, error: null });
      } else {
        publish({ error: pending ? "unknown" : "load" });
      }
    }
  }

  return {
    async refresh() {
      if (!current() || state.busy) return;
      publish({ busy: true });
      await reconcile();
      publish({ busy: false });
    },
    async submit(text: string) {
      const message = appealMessage(text);
      const result = state.result;
      if (!current() || state.busy || pending || !result?.can_appeal || !message) return;
      publish({ busy: true, error: null });
      try {
        const appeal = await request((signal) => api.openMatchAppeal(matchId, message, signal));
        if (!isAppeal(appeal) || appeal.message !== message || result.appeals.some((item) => item.id === appeal.id)) {
          throw new Error("Invalid appeal submission response");
        }
        publish({ result: { ...result, can_appeal: false, appeals: [appeal, ...result.appeals] } });
      } catch (error) {
        if (!current()) return;
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
          publish({ result: null, error: null });
        } else {
          pending = { message, previous: new Set(result.appeals.map((appeal) => appeal.id)) };
          // The server may already have committed the request. Read the latest
          // record and eligibility before allowing another explicit submission.
          await reconcile();
        }
      } finally {
        publish({ busy: false });
      }
    },
    close() {
      closed = true;
      interrupt?.();
    },
  };
}
