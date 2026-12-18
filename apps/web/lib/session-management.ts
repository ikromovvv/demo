import { call, type LoginSessionRow } from "./api.ts";

export type ManagedSession = LoginSessionRow & { country_code?: string | null };

type SessionAction = "current" | "others" | number;
export type SessionSnapshot = {
  rows: ManagedSession[] | null;
  busy: boolean;
  error: "load" | "change" | null;
  ended: number | null;
};

const api = {
  list: (token: string, signal: AbortSignal) =>
    call<{ results: ManagedSession[] }>("/auth/sessions", {
      headers: { Authorization: `Token ${token}` }, signal, cache: "no-store",
    }),
  end: (token: string, id: number, signal: AbortSignal) =>
    call<null>(`/auth/sessions/${id}`, { method: "DELETE", headers: { Authorization: `Token ${token}` }, signal }),
  others: (token: string, signal: AbortSignal) =>
    call<{ ended: number }>("/auth/sessions/revoke-others", {
      method: "POST", headers: { Authorization: `Token ${token}` }, signal,
    }),
  logout: (token: string, signal: AbortSignal) =>
    call<null>("/auth/logout", { method: "POST", headers: { Authorization: `Token ${token}` }, signal }),
};

export function sessionCountry(code: string | null | undefined, locale: string): string | null {
  if (!code || !/^[A-Z]{2}$/.test(code) || code === "XX" || code === "ZZ") return null;
  try {
    return new Intl.DisplayNames(locale, { type: "region", fallback: "none" }).of(code) ?? null;
  } catch {
    return code;
  }
}

export function createSessionControls(
  token: string,
  readToken: () => string | null,
  publish: (state: SessionSnapshot) => void,
  signedOut: () => void,
  transport = api,
) {
  const abort = new AbortController();
  const { signal } = abort;
  const current = () => !signal.aborted && readToken() === token;
  let state: SessionSnapshot = { rows: null, busy: false, error: null, ended: null };
  function update(patch: Partial<SessionSnapshot>) {
    if (!current()) return;
    state = { ...state, ...patch };
    publish(state);
  }
  async function read() {
    try {
      const { results } = await transport.list(token, signal);
      if (!Array.isArray(results)) throw new Error("Invalid session list");
      update({ rows: results });
    } catch {
      update({ error: "load" });
    }
  }
  return {
    async refresh() {
      if (!current() || state.busy) return;
      update({ busy: true, error: null });
      try { await read(); }
      finally { update({ busy: false }); }
    },
    async revoke(action: SessionAction) {
      if (!current() || state.busy) return;
      if (action !== "current" && !state.rows?.some((row) =>
        !row.current && (action === "others" || row.id === action))) return;
      update({ busy: true, error: null, ended: null });
      try {
        if (action === "current") {
          try { await transport.logout(token, signal); }
          catch (error) {
            if (!(error && typeof error === "object" && "status" in error && error.status === 401)) throw error;
          }
          if (current()) signedOut();
          return;
        }
        if (action === "others") {
          const { ended } = await transport.others(token, signal);
          if (!Number.isSafeInteger(ended) || ended < 0) throw new Error("Invalid session revocation count");
          update({ rows: state.rows?.filter((row) => row.current) ?? null, ended });
        } else {
          await transport.end(token, action, signal);
          update({ rows: state.rows?.filter((row) => row.id !== action) ?? null, ended: 1 });
        }
        if (current()) await read();
      } catch {
        update({ error: "change" });
      } finally {
        update({ busy: false });
      }
    },
    close() { abort.abort(); },
  };
}
