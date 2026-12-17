import { serverAddress } from "./logic.ts";
import { isSessionToken } from "./sessionGuard.ts";

interface Storage {
  load(key: string): Promise<string | null>;
  save(key: string, value: string): Promise<void>;
  drop(key: string): Promise<void>;
}

interface Session {
  base: string;
  token: string;
}

const SESSION_KEY = "session.v1";
const LEGACY_TOKEN_KEY = "token";
const CLEARED = "null";

function isSession(value: unknown): value is Session {
  if (typeof value !== "object" || value === null) return false;
  const { base, token } = value as Partial<Session>;
  return typeof base === "string" && serverAddress(base).base === base && isSessionToken(token);
}

export function createSessionStore(storage: Storage) {
  let queue = Promise.resolve();

  function enqueue<T>(operation: () => Promise<T>): Promise<T> {
    const result = queue.then(operation);
    queue = result.then(() => undefined, () => undefined);
    return result;
  }

  async function clearRecord(): Promise<void> {
    try {
      await storage.drop(SESSION_KEY);
    } catch {
      await storage.save(SESSION_KEY, CLEARED);
    }
  }

  return {
    restore: () => enqueue(async (): Promise<Session | null> => {
      // A legacy token and server were written independently and may never have been paired.
      if (await storage.load(LEGACY_TOKEN_KEY) !== null) await storage.drop(LEGACY_TOKEN_KEY);
      const raw = await storage.load(SESSION_KEY);
      if (raw === null || raw === CLEARED) return null;
      let record: unknown;
      try {
        record = JSON.parse(raw);
      } catch {
        // Corrupt records follow the same cleanup path as invalid records.
      }
      if (isSession(record)) return { base: record.base, token: record.token };
      await clearRecord();
      return null;
    }),
    write: (base: string, token: string) => enqueue(async () => {
      const record = { base, token };
      if (!isSession(record)) throw new Error("Invalid session");
      try {
        await storage.save(SESSION_KEY, JSON.stringify(record));
      } catch {
        // A rejected replacement can leave the previous session in storage.
        await clearRecord().catch(() => {});
        throw new Error("Could not save session");
      }
    }),
    clear: () => enqueue(clearRecord),
  };
}
