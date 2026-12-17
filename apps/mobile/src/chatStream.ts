import { ApiError, type Api } from "./api.ts";

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

export interface ChatReply {
  reply: string;
  ungrounded?: string[];
  spent_usd: number;
  budget_usd: number;
}

type ChatResponse = Pick<Response, "ok" | "status" | "headers"> & {
  readonly body: ReadableStream<Uint8Array> | null;
};

export type ChatTransport = (
  url: string,
  init: {
    method: "POST";
    headers: Record<string, string>;
    body: string;
    credentials: "omit";
    redirect: "error";
    signal: AbortSignal;
  },
) => Promise<ChatResponse>;

// Match the web protocol without importing outside the Expo project.
const MAX_RESPONSE_BYTES = 512 * 1024;
const MAX_LINE_LENGTH = 128 * 1024;

function invalidResponse() {
  return new ApiError("The coaching response was interrupted or invalid.", 0, "chat_stream_invalid");
}

function cancelled() {
  return new ApiError("The coaching request ended.", 0, "chat_stream_cancelled");
}

function parse(value: string): Record<string, unknown> {
  let event: unknown;
  try {
    event = JSON.parse(value);
  } catch {
    throw invalidResponse();
  }
  if (!event || typeof event !== "object" || Array.isArray(event)) throw invalidResponse();
  return event as Record<string, unknown>;
}

function replyFrom(event: Record<string, unknown>): ChatReply {
  const { reply, ungrounded, spent_usd, budget_usd } = event;
  if (typeof reply !== "string" || !reply.trim()
    || typeof spent_usd !== "number" || !Number.isFinite(spent_usd) || spent_usd < 0
    || typeof budget_usd !== "number" || !Number.isFinite(budget_usd) || budget_usd < 0
    || (ungrounded !== undefined && (!Array.isArray(ungrounded) || !ungrounded.every((item) => typeof item === "string")))) {
    throw invalidResponse();
  }
  return { reply, ungrounded, spent_usd, budget_usd };
}

async function consumeBody(
  body: ReadableStream<Uint8Array>,
  signal: AbortSignal,
  requireCurrent: () => void,
  consume: (chunk: string) => void,
): Promise<void> {
  const decoder = new TextDecoder("utf-8", { fatal: true });
  const reader = body.getReader();
  const cancel = () => { void reader.cancel().catch(() => {}); };
  signal.addEventListener("abort", cancel, { once: true });
  let bytes = 0;
  try {
    for (;;) {
      requireCurrent();
      const { value, done } = await reader.read();
      requireCurrent();
      bytes += value?.byteLength ?? 0;
      if (bytes > MAX_RESPONSE_BYTES) throw invalidResponse();
      let chunk: string;
      try {
        // Flush pending UTF-8 bytes at EOF so malformed final bytes fail closed.
        chunk = decoder.decode(value, { stream: !done });
      } catch {
        throw invalidResponse();
      }
      consume(chunk);
      if (done) return;
    }
  } finally {
    signal.removeEventListener("abort", cancel);
    cancel();
    reader.releaseLock();
  }
}

async function readStream(
  body: ReadableStream<Uint8Array>,
  signal: AbortSignal,
  requireCurrent: () => void,
  onProgress: (characters: number) => void,
): Promise<ChatReply> {
  let pending = "";
  let characters = 0;
  let started = false;
  let reply: ChatReply | undefined;
  let failure: ApiError | undefined;
  await consumeBody(body, signal, requireCurrent, (chunk) => {
    pending += chunk;
    let end = pending.indexOf("\n");
    while (end !== -1) {
      requireCurrent();
      if (end > MAX_LINE_LENGTH || reply || failure) throw invalidResponse();
      const event = parse(pending.slice(0, end));
      pending = pending.slice(end + 1);
      if (!started && event.type === "start") {
        started = true;
      } else if (started && event.type === "progress") {
        const count = event.characters;
        if (typeof count !== "number" || !Number.isSafeInteger(count) || count < characters) throw invalidResponse();
        if (count > characters) onProgress(count);
        characters = count;
      } else if (started && event.type === "done") {
        reply = replyFrom(event);
      } else if (started && event.type === "error") {
        if (typeof event.code !== "string" || typeof event.detail !== "string") throw invalidResponse();
        failure = new ApiError(event.detail, 200, event.code);
      } else {
        throw invalidResponse();
      }
      end = pending.indexOf("\n");
    }
    if (pending.length > MAX_LINE_LENGTH) throw invalidResponse();
  });
  if (pending || (!reply && !failure)) throw invalidResponse();
  if (failure) throw failure;
  return reply!;
}

function httpError(status: number, body?: Record<string, unknown>) {
  const code = typeof body?.code === "string" ? body.code : undefined;
  const detail = body?.detail ?? (body && Object.values(body).find(Array.isArray)?.[0]);
  return new ApiError(typeof detail === "string" ? detail : `HTTP ${status}`, status, code);
}

export async function chatCoach(
  api: Api,
  message: string,
  history: ChatTurn[],
  lang: string,
  signal: AbortSignal,
  onProgress: (characters: number) => void,
  transport: ChatTransport,
): Promise<ChatReply> {
  const token = api.token;
  const requireCurrent = () => {
    if (!api.isCurrentToken(token, signal)) throw cancelled();
  };

  try {
    requireCurrent();
    const response = await transport(`${api.base}/ai/chat`, {
      method: "POST",
      headers: {
        Authorization: `Token ${token}`,
        "Content-Type": "application/json",
        Accept: "application/json, application/x-ndjson",
      },
      body: JSON.stringify({ message, history, lang, stream: true }),
      credentials: "omit",
      redirect: "error",
      signal,
    });
    const body = response.body;
    if (!api.isCurrentToken(token, signal)) {
      void body?.cancel().catch(() => {});
      throw cancelled();
    }
    if (response.status === 401) {
      void body?.cancel().catch(() => {});
      api.expireIfCurrent(token, signal);
      throw httpError(401);
    }

    const format = response.headers.get("Content-Type")?.split(";")[0]?.trim().toLowerCase();
    if (!body || (format !== "application/json" && !(response.ok && format === "application/x-ndjson"))) {
      void body?.cancel().catch(() => {});
      throw response.ok ? invalidResponse() : httpError(response.status);
    }
    if (format === "application/x-ndjson") {
      const reply = await readStream(body, signal, requireCurrent, onProgress);
      requireCurrent();
      return reply;
    }
    let source = "";
    try {
      await consumeBody(body, signal, requireCurrent, (chunk) => { source += chunk; });
      requireCurrent();
      const event = parse(source);
      if (response.ok) return replyFrom(event);
      throw httpError(response.status, event);
    } catch (error) {
      if (!response.ok && !(error instanceof ApiError && error.status === response.status)) {
        throw httpError(response.status);
      }
      throw error;
    }
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) throw error;
    requireCurrent();
    throw error;
  }
}
