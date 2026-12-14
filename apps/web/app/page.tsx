"use client";

import Link from "next/link";
import { BarChart3, Bell, Brain, Clapperboard, Search, ShieldCheck, Upload, Users } from "lucide-react";
import { LegalLinks } from "@/components/Legal";
import { Logo } from "@/components/Logo";
import { LangSwitch, useT, type Key } from "@/lib/i18n";

const NAV: { href: string; label: Key; active?: boolean }[] = [
  { href: "/", label: "land.home", active: true },
  { href: "/dashboard", label: "land.analyze" },
  { href: "/coach", label: "land.coach" },
  { href: "/teams", label: "land.teams" },
  { href: "/community", label: "land.community" },
];

const FEATURES = [
  { icon: BarChart3, n: 1 },
  { icon: Brain, n: 2 },
  { icon: Clapperboard, n: 3 },
  { icon: Users, n: 4 },
];

function HeroMark() {
  return (
    <div className="relative mx-auto aspect-square w-full max-w-[440px]" aria-hidden="true">
      <div className="absolute inset-[8%] rounded-full bg-primary/30 blur-[80px]" />
      <div className="absolute inset-[22%] rounded-full bg-cyan/20 blur-[60px]" />
      <svg viewBox="0 0 400 400" className="animate-float relative h-full w-full drop-shadow-[0_30px_60px_rgba(109,40,217,0.55)]">
        <defs>
          <linearGradient id="hero-face" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#5EEBFF" />
            <stop offset=".45" stopColor="#9B7BFF" />
            <stop offset="1" stopColor="#5B21B6" />
          </linearGradient>
          <linearGradient id="hero-depth" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#3B1C8C" />
            <stop offset="1" stopColor="#1E0B4D" />
          </linearGradient>
          <linearGradient id="hero-inner" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#C4B5FD" stopOpacity=".95" />
            <stop offset="1" stopColor="#855CFF" stopOpacity=".7" />
          </linearGradient>
        </defs>
        {/* extruded depth */}
        <path d="M92 86 Q92 62 118 76 L320 186 Q350 204 320 222 L118 334 Q92 348 92 322 Z" transform="translate(18 18)" fill="url(#hero-depth)" />
        {/* face ring */}
        <path d="M92 86 Q92 62 118 76 L320 186 Q350 204 320 222 L118 334 Q92 348 92 322 Z" fill="url(#hero-face)" />
        <path d="M134 140 L262 204 L134 270 Z" fill="#0B0F1A" />
        <path d="M152 170 L222 204 L152 240 Z" fill="url(#hero-inner)" />
        <path d="M100 92 Q100 76 118 86 L300 186" fill="none" stroke="#fff" strokeOpacity=".55" strokeWidth="4" strokeLinecap="round" />
      </svg>
    </div>
  );
}

export default function Landing() {
  const t = useT();
  return (
    <div className="relative min-h-dvh overflow-hidden">
      <div className="grid-bg pointer-events-none absolute inset-0" />
      <div className="pointer-events-none absolute -right-40 top-0 h-[640px] w-[900px] bg-[radial-gradient(closest-side,rgba(133,92,255,0.22),transparent)]" />

      <header className="relative z-10 mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-5 sm:gap-6 sm:px-6">
        <Logo />
        <nav aria-label="Primary" className="hidden rounded-full border border-line bg-surface/70 p-1 backdrop-blur md:block">
          <ul className="flex items-center gap-1 text-sm">
            {NAV.map((n) => (
              <li key={n.label}>
                <Link
                  href={n.href}
                  aria-current={n.active ? "page" : undefined}
                  className={`block rounded-full px-4 py-1.5 transition-colors ${n.active ? "bg-primary font-semibold text-white" : "text-muted hover:text-ink"}`}
                >
                  {t(n.label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="flex items-center gap-2">
          <LangSwitch className="mr-1" />
          <button aria-label={t("land.search")} className="hidden rounded-full p-2 sm:block text-muted hover:bg-elevated hover:text-ink"><Search size={18} /></button>
          <button aria-label={t("shell.notifications")} className="hidden rounded-full p-2 sm:block text-muted hover:bg-elevated hover:text-ink"><Bell size={18} /></button>
          <Link href="/login" className="ml-1 rounded-full border border-line px-4 py-1.5 text-sm font-medium hover:border-primary">
            {t("shell.signIn")}
          </Link>
        </div>
      </header>

      <main id="main" className="relative z-10 mx-auto max-w-7xl px-6">
        <section className="grid items-center gap-10 pb-12 pt-10 md:grid-cols-[1.1fr_1fr] md:pt-16">
          <div>
            <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-line bg-surface/70 px-3 py-1 text-xs text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-cyan" /> {t("land.tagline")}
            </p>
            <h1 className="text-5xl font-extrabold leading-[1.05] tracking-tight md:text-6xl">
              {t("land.h1a")}
              <br />
              {t("land.h1b")} <span className="text-gradient">{t("land.h1c")}</span>
            </h1>
            <p className="mt-5 max-w-md text-lg leading-relaxed text-muted">
              {t("land.lead")}
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/matches" className="btn-primary inline-flex items-center gap-2 rounded-xl px-6 py-3 font-semibold text-white">
                <Upload size={18} /> {t("land.upload")}
              </Link>
              <Link href="/dashboard" className="inline-flex items-center gap-2 rounded-xl border border-line bg-surface/60 px-6 py-3 font-semibold hover:border-primary">
                {t("land.sample")}
              </Link>
            </div>
            <p className="mt-6 flex items-center gap-2 text-xs text-muted">
              <ShieldCheck size={14} className="text-success" />
              {t("land.trust")}
            </p>
          </div>
          <HeroMark />
        </section>

        <section aria-labelledby="features" className="pb-20">
          <h2 id="features" className="sr-only">{t("land.features")}</h2>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map(({ icon: Icon, n }) => (
              <li key={n} className="card group p-5 transition-colors hover:border-primary/60">
                <span className="mb-4 inline-flex rounded-xl bg-primary/15 p-2.5 text-primary ring-1 ring-primary/30">
                  <Icon size={20} />
                </span>
                <h3 className="text-sm text-muted">
                  {t(`land.f${n}a` as Key)}
                  <span className="block text-base font-semibold text-ink">{t(`land.f${n}b` as Key)}</span>
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{t(`land.f${n}c` as Key)}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>
      <LegalLinks className="py-8" />
    </div>
  );
}
