"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { Loader2, XCircle } from "lucide-react";
import { Logo } from "@/components/Logo";
import { loginExchange, setToken } from "@/lib/api";
import { useT } from "@/lib/i18n";

function ProviderCallback() {
  const params = useSearchParams();
  const router = useRouter();
  const t = useT();
  const [error, setError] = useState<string | null>(params.get("error"));
  const once = useRef(false);

  useEffect(() => {
    if (once.current) return; // StrictMode double effect: the code is single-use
    once.current = true;
    const code = params.get("code");
    const next = params.get("next") ?? "/matches";
    const safeNext = next.startsWith("/") && !next.startsWith("//") ? next : "/matches";
    if (!code) return;
    loginExchange(code)
      .then((r) => {
        setToken(r.token);
        router.replace(safeNext);
      })
      .catch((e: Error) => setError(e.message));
  }, [params, router]);

  return (
    <main id="main" className="card-glow w-full max-w-sm p-7 text-center">
      <div className="flex justify-center"><Logo /></div>
      {error ? (
        <>
          <XCircle className="mx-auto mt-6 text-error" size={32} aria-hidden="true" />
          <h1 className="mt-3 font-bold">{t("cb.failed")}</h1>
          <p role="alert" className="mt-2 text-sm text-muted">{error}</p>
          <Link href="/login" className="btn-primary mt-6 inline-block rounded-xl px-5 py-2.5 text-sm font-semibold text-white">{t("cb.retry")}</Link>
        </>
      ) : (
        <>
          <Loader2 className="mx-auto mt-6 animate-spin text-primary motion-reduce:animate-none" size={32} aria-hidden="true" />
          <p className="mt-3 text-sm text-muted" aria-live="polite">{t("cb.signing")}</p>
        </>
      )}
    </main>
  );
}

export default function ProviderCallbackPage() {
  return (
    <div className="grid min-h-dvh place-items-center px-4">
      <Suspense fallback={null}>
        <ProviderCallback />
      </Suspense>
    </div>
  );
}
