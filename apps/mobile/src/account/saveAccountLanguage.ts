import type { Api } from "../api.ts";
import type { Lang } from "../i18n.ts";

export async function saveAccountLanguage(
  api: Pick<Api, "call" | "isCurrentToken">,
  credential: string | null,
  owner: number,
  language: Lang,
  signal: AbortSignal,
): Promise<boolean> {
  if (!credential || !api.isCurrentToken(credential, signal)) return false;

  const profile = await api.call<{ id: number; language: string }>("/auth/me", { language }, "PATCH", signal);
  if (!api.isCurrentToken(credential, signal)) return false;
  if (profile?.id !== owner || profile.language !== language) {
    throw new Error("Account language did not match the saved preference");
  }
  return true;
}
