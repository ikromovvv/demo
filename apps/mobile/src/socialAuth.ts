import { Api, ApiError } from "./api.ts";
import { serverAddress } from "./logic.ts";

export const SOCIAL_CALLBACK = "uz.demolens.app://auth/callback";
export const SOCIAL_PROVIDERS = { steam: "Steam", faceit: "FACEIT", google: "Google", discord: "Discord" };
export type SocialProvider = keyof typeof SOCIAL_PROVIDERS;
export interface SocialHandoff { base: string; code: string; verifier: string }
type ExchangeResult = { token: string } | { otp: "otp_required" | "otp_invalid" };

const tokenShape = /^[\w-]{43}$/;
const base64urlAlphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

export function socialBase(address: string): string | null {
  const { base } = serverAddress(address, false);
  return base && new URL(base).pathname === "/api/v1" ? base : null;
}

export function availableProviders(payload: unknown): SocialProvider[] {
  const values = (payload as { providers?: unknown } | null)?.providers;
  if (!Array.isArray(values)) return [];
  return (Object.keys(SOCIAL_PROVIDERS) as SocialProvider[]).filter((provider) => values.includes(provider));
}

export function encodeSocialRandom(bytes: Uint8Array): string {
  let result = "";
  for (let i = 0; i < bytes.length; i += 3) {
    const a = bytes[i], b = bytes[i + 1] ?? 0, c = bytes[i + 2] ?? 0;
    result += base64urlAlphabet[a >> 2] + base64urlAlphabet[((a & 3) << 4) | (b >> 4)];
    if (i + 1 < bytes.length) result += base64urlAlphabet[((b & 15) << 2) | (c >> 6)];
    if (i + 2 < bytes.length) result += base64urlAlphabet[c & 63];
  }
  return result;
}

export function parseSocialCallback(url: string, state: string): string | null {
  const prefix = SOCIAL_CALLBACK + "?";
  if (!url.startsWith(prefix) || !tokenShape.test(state)) return null;
  const params = url.slice(prefix.length).split("&");
  if (params.length !== 2 || !params.includes(`state=${state}`)) return null;
  const code = params.find((value) => value.startsWith("code="))?.slice(5);
  return code && code.length === 43 && tokenShape.test(code) ? code : null;
}

export async function loadSocialProviders(base: string, signal: AbortSignal): Promise<SocialProvider[]> {
  return availableProviders(await new Api(base).call("/auth/mobile/providers", undefined, "GET", signal));
}

interface BrowserFlow {
  random: () => Promise<Uint8Array>;
  digest: (value: string) => Promise<string>;
  browser: (url: string, callback: string) => Promise<string | null>;
}

export async function openSocialSignIn(
  base: string, provider: SocialProvider, flow: BrowserFlow, signal: AbortSignal,
): Promise<SocialHandoff | null> {
  const [state, verifier] = (await Promise.all([flow.random(), flow.random()])).map(encodeSocialRandom);
  const challenge = (await flow.digest(verifier)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  if (signal.aborted) return null;
  const { ticket } = (await new Api(base).call<{ ticket?: string }>(
    "/auth/mobile/start", { provider, state, challenge }, "POST", signal,
  )) ?? {};
  if (signal.aborted) return null;
  if (typeof ticket !== "string" || ticket.length !== 43 || !tokenShape.test(ticket)) throw new Error("Invalid launch ticket");
  const url = await flow.browser(`${base}/auth/mobile/launch?ticket=${ticket}`, SOCIAL_CALLBACK);
  if (signal.aborted || url === null) return null;
  const code = parseSocialCallback(url, state);
  if (!code) throw new Error("Invalid callback");
  return { base, code, verifier };
}

export async function exchangeSocialCode(handoff: SocialHandoff, otp: string, signal: AbortSignal): Promise<ExchangeResult> {
  try {
    const result = await new Api(handoff.base).call<{ token: string }>(
      "/auth/exchange", { code: handoff.code, verifier: handoff.verifier, ...(otp ? { otp } : {}) }, "POST", signal,
    );
    if (typeof result?.token !== "string" || !result.token) throw new Error("Missing session token");
    return result;
  } catch (error) {
    if (error instanceof ApiError && (error.code === "otp_required" || error.code === "otp_invalid")) {
      return { otp: error.code };
    }
    throw error;
  }
}
