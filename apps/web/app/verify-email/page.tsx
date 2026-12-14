"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { confirmEmail } from "@/lib/api";
import { LangSwitch, useT } from "@/lib/i18n";

export default function VerifyEmailPage() {
  const t = useT();
  const [state, setState] = useState<"working" | "ok" | "bad">("working");
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token");
    if (!token) return setState("bad");
    confirmEmail(token).then(() => setState("ok")).catch(() => setState("bad"));
  }, []);
  return (
    <div className="relative grid min-h-dvh place-items-center px-4">
      <main id="main" className="card-glow w-full max-w-sm p-7 text-center">
        <div className="flex items-center justify-between"><Logo /><LangSwitch /></div>
        <h1 className="mt-6 text-xl font-bold">{t("ve.title")}</h1>
        <p role="status" className={`mt-3 text-sm ${state === "ok" ? "text-success" : state === "bad" ? "text-error" : "text-muted"}`}>
          {t(state === "ok" ? "ve.ok" : state === "bad" ? "ve.bad" : "ve.working")}
        </p>
        <Link href="/settings#notifications" className="mt-5 inline-block rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white">{t("ve.toSettings")}</Link>
      </main>
    </div>
  );
}
