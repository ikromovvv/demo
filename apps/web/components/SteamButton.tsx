"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { providerSignIn } from "@/lib/api";
import { useT } from "@/lib/i18n";

type Provider = "steam" | "faceit";

/* Provider-coloured buttons with generic glyphs: no Valve or FACEIT logo artwork. */
const LOOK: Record<Provider, { cls: string; glyph: React.ReactNode }> = {
  steam: {
    cls: "bg-gradient-to-r from-[#171a21] to-[#2a475e] ring-[#66c0f4]/40 hover:ring-[#66c0f4]",
    glyph: (
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="16" cy="8" r="4.5" fill="none" stroke="#66c0f4" strokeWidth="2" />
        <circle cx="16" cy="8" r="1.8" fill="#66c0f4" />
        <circle cx="7.5" cy="16.5" r="3" fill="none" stroke="#c7d5e0" strokeWidth="2" />
        <path d="M10 15 L13.5 11" stroke="#c7d5e0" strokeWidth="2" strokeLinecap="round" />
      </svg>
    ),
  },
  faceit: {
    cls: "bg-gradient-to-r from-[#1f1f1f] to-[#3a1a08] ring-[#ff5500]/40 hover:ring-[#ff5500]",
    glyph: (
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M5 19 L12 4 L19 19" fill="none" stroke="#ff5500" strokeWidth="2.5" strokeLinejoin="round" />
        <path d="M8.5 14 H15.5" stroke="#ff5500" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
    ),
  },
};

interface Props {
  label?: string;
  next?: string;
  onError?: (msg: string) => void;
}

function ProviderButton({ provider, label, next = "/matches", onError }: Props & { provider: Provider }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const look = LOOK[provider];
  return (
    <button
      type="button"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await providerSignIn(provider, next);
        } catch (e) {
          setBusy(false);
          const msg = (e as Error).message;
          onError?.(
            msg === "Failed to fetch" ? t("err.api") : msg.includes("faceit_not_configured") ? t("faceit.notConfigured") : msg,
          );
        }
      }}
      className={`flex w-full items-center justify-center gap-2.5 rounded-xl py-2.5 text-sm font-semibold text-white ring-1 transition disabled:opacity-60 ${look.cls}`}
    >
      {busy ? <Loader2 size={18} className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : look.glyph}
      {busy
        ? t(provider === "steam" ? "steam.redirecting" : "faceit.redirecting")
        : label ?? t(provider === "steam" ? "login.steam" : "faceit.login")}
    </button>
  );
}

export const SteamButton = (p: Props) => <ProviderButton provider="steam" {...p} />;
export const FaceitButton = (p: Props) => <ProviderButton provider="faceit" {...p} />;
