"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BarChart3, Clapperboard, Crown, LayoutDashboard, LifeBuoy, Menu, Search, Settings, ShieldCheck, Swords, Trophy, X,
} from "lucide-react";
import { getMe, getToken, type Me } from "@/lib/api";
import { LangSwitch, useT, type Key } from "@/lib/i18n";
import { Logo } from "./Logo";
import { NotificationBell } from "./NotificationBell";

export const SECTIONS: { href: string; label: Key; icon: typeof Swords }[] = [
  { href: "/dashboard", label: "nav.dashboard", icon: LayoutDashboard },
  { href: "/matches", label: "nav.matches", icon: Swords },
  { href: "/highlights", label: "nav.highlights", icon: Clapperboard },
  { href: "/analytics", label: "nav.analytics", icon: BarChart3 },
  { href: "/leaderboard", label: "nav.leaderboard", icon: Trophy },
];

function NavList({ onNavigate, staff, admin }: { onNavigate?: () => void; staff?: boolean; admin?: boolean }) {
  const path = usePathname();
  const t = useT();
  const item = (href: string, label: Key, Icon: typeof Swords) => {
    const active = path === href || path.startsWith(`${href}/`);
    return (
      <li key={href}>
        <Link
          href={href}
          onClick={onNavigate}
          aria-current={active ? "page" : undefined}
          className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors ${
            active
              ? "bg-gradient-to-r from-primary to-deep font-semibold text-white shadow-[0_0_24px_-6px_rgba(133,92,255,0.9)]"
              : "text-muted hover:bg-elevated hover:text-ink"
          }`}
        >
          <Icon size={18} aria-hidden="true" />
          {t(label)}
        </Link>
      </li>
    );
  };
  return (
    <div className="flex h-full flex-col">
      <ul className="space-y-1">{SECTIONS.map((s) => item(s.href, s.label, s.icon))}{staff && item("/review", "nav.review", ShieldCheck)}{admin && item("/admin", "nav.admin", Settings)}</ul>
      <div className="mt-auto space-y-3 pt-6">
        <ul className="space-y-1">{item("/support", "nav.support", LifeBuoy)}{item("/settings", "nav.settings", Settings)}</ul>
        <Link
          href="/pro"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-deep to-primary px-4 py-3 text-sm font-semibold text-white ring-1 ring-primary/50"
        >
          <Crown size={18} className="text-warning" aria-hidden="true" /> {t("nav.pro")}
        </Link>
      </div>
    </div>
  );
}

/** Thumb-reach navigation on phones (the sidebar is a drawer there). Hidden from large screens. */
function BottomBar() {
  const path = usePathname();
  const t = useT();
  return (
    <nav aria-label={t("shell.mobileNav")} className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-[#0d1220]/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
      {SECTIONS.map(({ href, label, icon: Icon }) => {
        const active = path === href || path.startsWith(`${href}/`);
        return (
          <Link key={href} href={href} aria-current={active ? "page" : undefined}
            className={`flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 text-[11px] ${active ? "font-semibold text-primary" : "text-muted"}`}>
            <Icon size={20} aria-hidden="true" />
            <span className="max-w-full truncate">{t(label)}</span>
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const t = useT();
  useEffect(() => {
    if (getToken()) getMe().then(setMe).catch(() => setMe(null));
  }, []);
  const name = me?.faceit_nickname || me?.username;
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line bg-[#0d1220] px-4 py-5 lg:flex">
        <div className="mb-8 px-2">
          <Logo href="/" />
        </div>
        <nav aria-label="App" className="flex-1">
          <NavList staff={!!me?.is_staff} admin={!!me?.admin_scopes?.length} />
        </nav>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <nav aria-label="App" className="absolute inset-y-0 left-0 flex w-72 flex-col bg-surface px-4 py-5">
            <div className="mb-6 flex items-center justify-between px-2">
              <Logo />
              <button aria-label={t("shell.closeMenu")} onClick={() => setOpen(false)} className="rounded-lg p-2 hover:bg-elevated"><X size={18} /></button>
            </div>
            <NavList staff={!!me?.is_staff} admin={!!me?.admin_scopes?.length} onNavigate={() => setOpen(false)} />
          </nav>
        </div>
      )}

      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-line/60 bg-bg/80 px-4 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))] backdrop-blur md:px-8">
          <button aria-label={t("shell.openMenu")} onClick={() => setOpen(true)} className="rounded-lg p-2 hover:bg-elevated lg:hidden"><Menu size={20} /></button>
          <form role="search" className="relative max-w-md flex-1" onSubmit={(e) => e.preventDefault()}>
            <label htmlFor="q" className="sr-only">{t("shell.searchLabel")}</label>
            <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
            <input
              id="q"
              placeholder={t("shell.search")}
              className="w-full rounded-xl border border-line bg-surface py-2 pl-9 pr-3 text-sm placeholder:text-muted/70 focus:border-primary focus:outline-none"
            />
          </form>
          <div className="ml-auto flex items-center gap-2">
            <LangSwitch />
            <NotificationBell />
            {name ? (
              <Link href="/settings" className="flex items-center gap-2 rounded-full py-1 pl-1 pr-3 hover:bg-elevated">
                <span className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-cyan to-primary text-xs font-bold uppercase text-bg" aria-hidden="true">
                  {name.slice(0, 2)}
                </span>
                <span className="hidden max-w-[140px] truncate text-left text-sm leading-tight sm:block">
                  {name}
                  <span className="block text-[11px] font-semibold capitalize text-primary">{me?.role === "user" ? t("shell.free") : me?.role}</span>
                </span>
              </Link>
            ) : (
              <Link href="/login" className="rounded-full border border-line px-4 py-1.5 text-sm font-medium hover:border-primary">
                {t("shell.signIn")}
              </Link>
            )}
          </div>
        </header>
        <main id="main" className="mx-auto max-w-7xl px-4 py-6 pb-24 md:px-8 lg:pb-6">
          {children}
        </main>
      </div>
      <BottomBar />
    </div>
  );
}
