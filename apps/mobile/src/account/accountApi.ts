import type { Api } from "../api.ts";

type Client = Pick<Api, "call">;
export type TwoFactorStatus = { enabled: boolean; recovery_left: number; has_password: boolean };
export type ApiKey = { suspended?: boolean; id: number; name: string; prefix: string; scopes: string[]; revoked: boolean; use_count: number };
export type Webhook = { suspended?: boolean; id: number; url: string; events: string[]; active: boolean };
export type WebhookTest = { ok: boolean; status_code: number | null; error: string };

export function accountApi(api: Client) {
  return {
    twoFactor: (signal?: AbortSignal) => api.call<TwoFactorStatus>("/auth/2fa/status", undefined, "GET", signal),
    setupTwoFactor: () => api.call<{ secret: string }>("/auth/2fa/setup", {}),
    enableTwoFactor: (code: string) => api.call<{ recovery_codes: string[] }>("/auth/2fa/enable", { code: code.trim() }),
    disableTwoFactor: (password: string, code: string) => api.call<{ enabled: false }>("/auth/2fa/disable", { password, code: code.trim() }),
    keys: (signal?: AbortSignal) => api.call<{ results: ApiKey[]; scopes: string[] }>("/auth/api-keys", undefined, "GET", signal),
    createKey: (name: string, scopes: string[]) => api.call<ApiKey & { secret: string }>("/auth/api-keys", { name: name.trim(), scopes }),
    revokeKey: (id: number) => api.call<null>(`/auth/api-keys/${id}`, undefined, "DELETE"),
    webhooks: (signal?: AbortSignal) => api.call<{ results: Webhook[]; events: string[] }>("/auth/webhooks", undefined, "GET", signal),
    createWebhook: (url: string, events: string[]) => api.call<Webhook & { secret: string }>("/auth/webhooks", { url: url.trim(), events }),
    deleteWebhook: (id: number) => api.call<null>(`/auth/webhooks/${id}`, undefined, "DELETE"),
    enableWebhook: (id: number) => api.call<Webhook>(`/auth/webhooks/${id}`, undefined, "POST"),
    testWebhook: (id: number) => api.call<WebhookTest>(`/auth/webhooks/${id}/test`, undefined, "POST"),
    deleteAccount: (username: string, password: string) =>
      api.call<{ demos_removed: number; demos_kept_for_others: number }>("/auth/me/delete", { username: username.trim(), password }),
  };
}

export function deletionAllowed(username: string, typed: string, password: string, hasPassword: boolean): boolean {
  return !!username && username === typed.trim() && (!hasPassword || !!password);
}

export function webhookUrlAccepted(input: string): boolean {
  try {
    const url = new URL(input.trim());
    return url.protocol === "https:" && !!url.hostname && !url.username && !url.password && !url.hash;
  } catch {
    return false;
  }
}

export type OneTimeSecret = { id: number; value: string };

export function retireSecret(secret: OneTimeSecret | null, id: number): OneTimeSecret | null {
  return secret?.id === id ? null : secret;
}
