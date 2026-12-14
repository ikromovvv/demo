"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { oauthProviders, oauthSignIn, type OAuthProvider } from "@/lib/api";
import { useT } from "@/lib/i18n";

/* Neutral provider-coloured buttons with a letter mark, not the providers' logo artwork. */
const LOOK: Record<OAuthProvider, { name: string; cls: string; mark: string }> = {
  google: { name: "Google", cls: "bg-white/95 text-[#1f1f1f] ring-white/40 hover:ring-white", mark: "G" },
  discord: { name: "Discord", cls: "bg-[#5865f2] text-white ring-[#5865f2]/40 hover:ring-white/60", mark: "D" },
};

export function useProviders() {
  const [p, setP] = useState<Record<string, boolean>>({});
  useEffect(() => { oauthProviders().then(setP).catch(() => {}); }, []);
  return p;
}

export function OAuthButton({ provider, link, next = "/matches", onError }: { provider: OAuthProvider; link?: boolean; next?: string; onError?: (m: string) => void }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const look = LOOK[provider];
  return (
    <button type="button" disabled={busy} className={`flex w-full items-center justify-center gap-2.5 rounded-xl py-2.5 text-sm font-semibold ring-1 transition disabled:opacity-60 ${look.cls}`}
      onClick={async () => {
        setBusy(true);
        try { await oauthSignIn(provider, next); } catch (e) {
          setBusy(false);
          const m = (e as Error).message;
          onError?.(m === "Failed to fetch" ? t("err.api") : m);
        }
      }}>
      {busy ? <Loader2 size={18} className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <span aria-hidden="true" className="grid h-5 w-5 place-items-center rounded bg-black/15 text-xs font-bold">{look.mark}</span>}
      {link ? t("oa.link", { name: look.name }) : t("oa.signin", { name: look.name })}
    </button>
  );
}

/** The sign-in buttons for providers the server has set up (none shown when none are). */
export function OAuthSignIn({ next, onError }: { next?: string; onError?: (m: string) => void }) {
  const p = useProviders();
  return (
    <>
      {(["google", "discord"] as const).filter((k) => p[k]).map((k) => <OAuthButton key={k} provider={k} next={next} onError={onError} />)}
    </>
  );
}
