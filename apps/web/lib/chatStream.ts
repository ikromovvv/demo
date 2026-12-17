export interface ChatReply {
  reply: string;
  ungrounded?: string[];
  spent_usd: number;
  budget_usd: number;
}

const MAX_RESPONSE_BYTES = 512 * 1024;
const MAX_LINE_LENGTH = 128 * 1024;

function invalidResponse(): Error {
  return Object.assign(new Error("The coaching response was interrupted or invalid."), { code: "chat_stream_invalid" });
}

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw invalidResponse();
  return value as Record<string, unknown>;
}

function replyFrom(event: Record<string, unknown>): ChatReply {
  const { reply, ungrounded, spent_usd, budget_usd } = event;
  if (typeof reply !== "string" || !reply.trim()
    || typeof spent_usd !== "number" || !Number.isFinite(spent_usd)
    || typeof budget_usd !== "number" || !Number.isFinite(budget_usd)
    || (ungrounded !== undefined && (!Array.isArray(ungrounded) || !ungrounded.every((item) => typeof item === "string")))) {
    throw invalidResponse();
  }
  return { reply, ungrounded, spent_usd, budget_usd };
}

function parse(value: string): Record<string, unknown> {
  try {
    return record(JSON.parse(value));
  } catch {
    throw invalidResponse();
  }
}

export async function readChatReply(response: Response, onProgress: (characters: number) => void): Promise<ChatReply> {
  const format = response.headers.get("Content-Type")?.split(";")[0]?.trim().toLowerCase();
  if ((format !== "application/json" && format !== "application/x-ndjson") || !response.body) {
    await response.body?.cancel().catch(() => {});
    throw invalidResponse();
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let total = 0;
  let pending = "";
  let characters = 0;
  let started = false;
  let result: ChatReply | undefined;
  let failure: Error | undefined;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (value) {
        total += value.byteLength;
        if (total > MAX_RESPONSE_BYTES) throw invalidResponse();
      }
      try {
        pending += decoder.decode(value, { stream: !done });
      } catch {
        throw invalidResponse();
      }
      if (format === "application/x-ndjson") {
        let end = pending.indexOf("\n");
        while (end !== -1) {
          if (end > MAX_LINE_LENGTH || result || failure) throw invalidResponse();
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
            result = replyFrom(event);
          } else if (started && event.type === "error") {
            if (typeof event.code !== "string" || typeof event.detail !== "string") throw invalidResponse();
            failure = Object.assign(new Error(event.detail), { code: event.code });
          } else {
            throw invalidResponse();
          }
          end = pending.indexOf("\n");
        }
        if (pending.length > MAX_LINE_LENGTH) throw invalidResponse();
      }
      if (done) break;
    }
    if (format === "application/json") return replyFrom(parse(pending));
    if (pending || (!result && !failure)) throw invalidResponse();
    if (failure) throw failure;
    return result!;
  } finally {
    void reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
