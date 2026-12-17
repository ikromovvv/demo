import { ApiError, type Api } from "./api.ts";
import type { Key } from "./i18n.ts";

export interface ChatRequest {
  api: Api;
  token: string;
  controller: AbortController;
}

export function createChatRequests() {
  let active: ChatRequest | null = null;

  function finish(request: ChatRequest) {
    if (active !== request) return false;
    active = null;
    return true;
  }

  return {
    start(api: Api, token: string) {
      if (active || !api.isCurrentToken(token)) return null;
      active = { api, token, controller: new AbortController() };
      return active;
    },
    isCurrent(request: ChatRequest) {
      return active === request && request.api.isCurrentToken(request.token, request.controller.signal);
    },
    cancel(request: ChatRequest) {
      if (finish(request)) request.controller.abort();
    },
    cancelActive() {
      if (active) {
        const { controller } = active;
        active = null;
        controller.abort();
      }
    },
    finish,
  };
}

const chatErrors: Partial<Record<string, Key>> = {
  unavailable: "chatUnavailable",
  budget: "chatBudget",
  busy: "chatBusy",
  refused: "chatRefused",
  ai_unsafe: "chatUnsafe",
};

export function chatErrorKey(error: unknown): Key {
  if (!(error instanceof ApiError)) return "chatInterrupted";
  if (error.status === 429) return "chatRateLimited";
  if (error.code && Object.hasOwn(chatErrors, error.code)) return chatErrors[error.code]!;
  if (error.status === 400) return "chatInvalidQuestion";
  return "chatInterrupted";
}
