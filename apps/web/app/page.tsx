"use client";

import Link from "next/link";
import { ArrowUpRight, BarChart3, Clapperboard, ShieldCheck, Upload } from "lucide-react";
import { LegalLinks } from "@/components/Legal";
import { MatchPreview } from "@/components/MatchPreview";
import { Logo } from "@/components/Logo";
import { LangSwitch, useT, type Key } from "@/lib/i18n";

const NAV: { href: string; label: Key }[] = [
  { href: "#steps", label: "land.how" },
  { href: "/dashboard", label: "land.analyze" },
  { href: "/coach", label: "land.coach" },
  { href: "/teams", label: "land.teams" },
  { href: "/highlights", label: "land.f3b" },
];

const STEPS = [
  { icon: Upload, n: 1, href: "/matches" },
  { icon: BarChart3, n: 2, href: "/matches/sample" },
  { icon: Clapperboard, n: 3, href: "/matches/sample#studio" },
];

export default function Landing() {
  const t = useT();
  return (
    <div className="relative min-h-dvh overflow-hidden">
      <div className="grid-bg pointer-events-none absolute inset-0" />
      <div className="pointer-events-none absolute -right-40 top-0 h-[640px] w-[900px] bg-[radial-gradient(closest-side,rgba(133,92,255,0.22),transparent)]" />

      <header className="relative z-10 mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-5 max-[389px]:flex-wrap max-[389px]:gap-y-3 max-[360px]:[&>a]:gap-1 max-[360px]:[&>a]:text-base sm:gap-6 sm:px-6">
        <Logo />
        <nav aria-label="Primary" className="hidden rounded-full border border-line bg-surface/70 p-1 backdrop-blur lg:block">
          <ul className="flex items-center gap-1 text-sm">
            {NAV.map((n) => (
              <li key={n.label}>
                <Link
                  href={n.href}
                  className="block rounded-full px-4 py-1.5 text-muted hover:bg-elevated hover:text-ink"
                >
                  {t(n.label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="flex min-w-0 items-center gap-2 max-[389px]:w-full max-[389px]:justify-between">
          <LangSwitch className="mr-1 min-w-0" />
          <Link href="/login" className="rounded-full border border-line px-3 py-1.5 text-sm font-medium hover:border-primary">
            {t("shell.signIn")}
          </Link>
        </div>
      </header>

      <main id="main" className="relative z-10 mx-auto max-w-7xl px-4 sm:px-6">
        <section className="grid items-center gap-10 pb-12 pt-10 lg:grid-cols-[1fr_1.1fr] md:pt-10">
          <div>
            <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-line bg-surface/70 px-3 py-1 text-xs text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-cyan" /> {t("land.tagline")}
            </p>
            <h1 className="text-[clamp(2.15rem,5vw,4.25rem)] font-extrabold leading-[1.05] tracking-tight">
              {t("land.h1a")}
              <br />
              {t("land.h1b")} <span className="text-gradient">{t("land.h1c")}</span>
            </h1>
            <p className="mt-5 max-w-md text-base sm:text-lg leading-relaxed text-muted">
              {t("land.lead")}
            </p>
            <div className="mt-8 flex flex-wrap gap-3 max-[360px]:flex-col max-sm:[&>a]:flex-1 max-sm:[&>a]:justify-center max-sm:[&>a]:whitespace-nowrap max-sm:[&>a]:px-3 max-sm:[&>a]:text-sm">
              <Link href="/matches" className="btn-primary inline-flex items-center gap-2 rounded-xl px-6 py-3 font-semibold text-white">
                <Upload size={18} /> {t("land.upload")}
              </Link>
              <Link href="/matches/sample#studio" className="inline-flex items-center gap-2 rounded-xl border border-line bg-surface/60 px-6 py-3 font-semibold hover:border-primary">
                {t("studio.try")}
              </Link>
            </div>
            <p className="mt-6 flex items-center gap-2 text-xs text-muted">
              <ShieldCheck size={14} className="text-success" />
              {t("land.trust")}
            </p>
          </div>
          <MatchPreview />
        </section>

        <section id="steps" aria-labelledby="how" className="border-t border-line pb-10 pt-8">
          <h2 id="how" className="mb-5 text-2xl font-bold tracking-tight">{t("land.how")}</h2>
          <ol className="grid gap-4 md:grid-cols-3">
            {STEPS.map(({ icon: Icon, n, href }) => (
              <li key={n}>
                <Link href={href} className="card group block h-full p-5 transition-colors hover:border-cyan/60">
                  <div className="mb-4 flex items-center gap-3">
                    <span className="rounded-xl bg-primary/15 p-2.5 text-[#bdaaff]"><Icon size={20} /></span>
                    <span className="font-mono text-xs text-muted">0{n}</span>
                    <ArrowUpRight size={18} className="ml-auto text-muted group-hover:text-cyan" />
                  </div>
                  <h3 className="text-lg font-semibold">{t(`land.step${n}` as Key)}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted">{t(`land.hint${n}` as Key)}</p>
                </Link>
              </li>
            ))}
          </ol>
        </section>
      </main>
      <LegalLinks className="py-8" />
    </div>
  );
}
