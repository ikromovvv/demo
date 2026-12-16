const FALLBACK = "/matches";

export function safeCallbackNext(next: string | null): string {
  if (!next?.startsWith("/") || next.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(next)) return FALLBACK;
  const base = "https://demolens.invalid";
  try {
    const url = new URL(next, base);
    if (url.origin !== base || url.pathname.startsWith("//") || /%(?:25|2f|5c|0[\da-f]|1[\da-f]|7f)/i.test(url.pathname)) return FALLBACK;
    return url.pathname + url.search + url.hash;
  } catch {
    return FALLBACK;
  }
}

export type ExchangeFailure = "challenge" | "invalid" | "locked" | "expired" | "retry";

export function exchangeFailure(error: unknown): ExchangeFailure {
  if (typeof error !== "object" || error === null || !("status" in error)) return "retry";
  if (error.status !== 400) return "retry";
  const code = "code" in error ? error.code : undefined;
  if (code === "otp_required") return "challenge";
  if (code === "otp_invalid") return "invalid";
  if (code === "otp_locked") return "locked";
  return "expired";
}
