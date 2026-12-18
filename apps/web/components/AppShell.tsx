"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import {
  BarChart3, Brain, Clapperboard, Crown, Flag, LayoutDashboard, LifeBuoy, Menu, Search, Settings, ShieldCheck, Swords, Trophy, UserRoundPlus, UsersRound, X, Scissors, Crosshair, GitCompareArrows, Medal, BookOpen, Coins, Video,
} from "lucide-react";
import { accountSession } from "@/lib/accountSession";
import { getMe, getToken, updateMe, SESSION_CHANGED, TOKEN_KEY, type Me } from "@/lib/api";
import { LangSwitch, useT, useI18n, type Key } from "@/lib/i18n";
import { playerProfilePath } from "@/lib/player-navigation";
import { Logo } from "./Logo";
import { RegionalProvider } from "@/lib/RegionalContext";
import { regionalPreferences, saveRegionalPreferences, type RegionalPatch, type RegionalPreferences } from "@/lib/regional";
import { NotificationBell } from "./NotificationBell";

type SignedInProfile = { profile: Me; token: string };

type Section = { href: string; label: Key; icon: typeof Swords };

export const SECTIONS: (Section & { shortLabel: Key })[] = [
  { href: "/dashboard", label: "nav.dashboard", shortLabel: "nav.shortDashboard", icon: LayoutDashboard },
  { href: "/matches", label: "nav.matches", shortLabel: "nav.shortMatches", icon: Swords },
  { href: "/highlights", label: "nav.highlights", shortLabel: "nav.shortHighlights", icon: Clapperboard },
  { href: "/analytics", label: "nav.analytics", shortLabel: "nav.shortAnalytics", icon: BarChart3 },
  { href: "/leaderboard", label: "nav.leaderboard", shortLabel: "nav.shortLeaderboard", icon: Trophy },
];

const SECONDARY_SECTIONS: Section[] = [
  { href: "/compare", label: "cmp.run", icon: GitCompareArrows },
  { href: "/coach", label: "nav.coach", icon: Brain },
  { href: "/teams", label: "nav.teams", icon: UsersRound },
  { href: "/friends", label: "nav.friends", icon: UserRoundPlus },
  { href: "/tournaments", label: "nav.tournaments", icon: Flag },
];

function NavList({ onNavigate, staff, admin }: { onNavigate?: () => void; staff?: boolean; admin?: boolean }) {
  const path = usePathname();
  const {profile} = useAccount();
  const { t,lang } = useI18n();
  const text = (uz:string,ru:string,en:string) => lang==="uz"?uz:lang==="ru"?ru:en;
  const sectionTitle = (name:string) => <p className="mb-2 pl-3 text-[10px] font-bold uppercase tracking-[.16em] text-muted/80">{name}</p>;
  const item = (href: string, label: Key | null, Icon: typeof Swords, custom?: string) => {
    const active = path === href || path.startsWith(`${href}/`);
    return (
      <li key={href}>
        <Link
          href={href}
          onClick={onNavigate}
          aria-current={active ? "page" : undefined}
          className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition-colors ${
            active
              ? "bg-primary/15 font-semibold text-primary"
              : "text-muted hover:bg-elevated hover:text-ink"
          }`}
        >
          <Icon size={18} className={active?"text-cyan":""} aria-hidden="true" />
          {label ? t(label) : custom}
        </Link>
      </li>
    );
  };
  return (
    <div className="flex min-h-full flex-col">
      {sectionTitle(text("O‘yinlar","Игра","Play"))}
      <ul className="space-y-0.5">
        {SECTIONS.slice(0,4).map((s) => item(s.href,s.label,s.icon))}
        {item("/replays",null,Video,"2D / 3D Replay")}
        {item("/reels",null,Video,text("Reels","Рилс","Reels"))}
        {item("/loadouts",null,ShieldCheck,text("Qurol to‘plamlari","Наборы оружия","Loadouts"))}
        {item("/crosshair",null,Crosshair,text("Nishon","Прицел","Crosshair"))}
        {item("/montage","mont.studio",Scissors)}
        {item("/records",null,Medal,text("Rekordlar","Рекорды","Records"))}
      </ul>
      <div className="mt-4 border-t border-line pt-4">{sectionTitle(text("Hamjamiyat","Сообщество","Community"))}</div>
      <ul className="space-y-0.5">
        {profile?.username && item(playerProfilePath(profile.username) || "/settings",null,UsersRound,text("Profilim","Мой профиль","My profile"))}
        {item("/leaderboard","nav.leaderboard",Trophy)}
        {SECONDARY_SECTIONS.map((s) => item(s.href, s.label, s.icon))}
        {staff && item("/review", "nav.review", ShieldCheck)}
        {admin && item("/admin", "nav.admin", Settings)}
      </ul>
      <div className="mt-auto space-y-3 pt-6">
        <ul className="space-y-0.5">{item("/guides",null,BookOpen,text("Qo‘llanmalar","Помощь","Guides"))}{item("/support", "nav.support", LifeBuoy)}{item("/settings", "nav.settings", Settings)}</ul>
        <Link
          href="/pro"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-xl bg-deep px-4 py-3 text-sm font-semibold text-white ring-1 ring-primary/50"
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
    <nav aria-label={t("shell.mobileNav")} className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-[#151618]/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
      {SECTIONS.map(({ href, label, shortLabel, icon: Icon }) => {
        const active = path === href || path.startsWith(`${href}/`);
        const title = t(label);
        const caption = t(shortLabel);
        return (
          <Link key={href} href={href} aria-current={active ? "page" : undefined} aria-label={caption === title ? title : `${caption} (${title})`}
            className={`flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 text-center text-[11px] ${active ? "font-semibold text-primary" : "text-muted"}`}>
            <Icon size={20} aria-hidden="true" />
            <span className="max-w-full break-words">{caption}</span>
          </Link>
        );
      })}
    </nav>
  );
}

const AccountContext = createContext<{
  id: number | null;
  sessionEpoch: number;
  profileError: boolean;
  profile: Me | null;
  ownsSession: (token: string) => boolean;
  updateRegion: (patch: RegionalPatch) => Promise<RegionalPreferences | null>;
}>({ id: null, sessionEpoch: 0, profileError: false, profile: null, ownsSession: () => false, updateRegion: async () => null });

function readToken() {
  try { return getToken(); } catch { return null; }
}
export const useAccount = () => useContext(AccountContext);

export function AppShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const drawer = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [invalidName, setInvalidName] = useState(false);
  const [signedIn, setSignedIn] = useState<SignedInProfile | null>(null);
  const me = signedIn?.profile ?? null;
  const [profileError,setProfileError] = useState(false);
  const [sessionEpoch, setSessionEpoch] = useState(0);
  const account = useMemo(() => {
    const token = signedIn?.token ?? null;
    return {
      id: me?.id ?? null,
      sessionEpoch, profileError,
      profile: me,
      ownsSession: (candidate: string) => token === candidate && readToken() === candidate,
      async updateRegion(patch: RegionalPatch) {
        if (!me) return null;
        const profile = await saveRegionalPreferences(patch, me.id, readToken, updateMe, token);
        if (!profile) return null;
        const preferences = regionalPreferences(profile);
        setSignedIn((current) => current?.profile.id === profile.id && current.token === token
          ? { ...current, profile: { ...current.profile, ...preferences } }
          : current);
        return preferences;
      },
    };
  }, [me, sessionEpoch, signedIn?.token, profileError]);
  const t = useT();
  const closeDrawer = () => drawer.current?.close();
  useEffect(() => {
    const session = accountSession<SignedInProfile | null>(readToken, async () => {
      const token = readToken();
      if (!token) return null;
      const profile = await getMe();
      return readToken() === token ? { profile, token } : null;
    }, setSignedIn, () => { setProfileError(false); setSessionEpoch((epoch) => epoch + 1); }, () => setProfileError(true));
    const onStorage = (event: StorageEvent) => {
      if (event.key === TOKEN_KEY || event.key === null) session.refresh();
    };
    session.refresh();
    window.addEventListener(SESSION_CHANGED, session.refresh);
    window.addEventListener("storage", onStorage);
    return () => {
      session.stop();
      window.removeEventListener(SESSION_CHANGED, session.refresh);
      window.removeEventListener("storage", onStorage);
    };
  }, []);
  useEffect(() => { drawer.current?.close(); }, [path]);
  useEffect(() => {
    const wideScreen = window.matchMedia("(min-width: 64rem)");
    const closeOnWideScreen = () => { if (wideScreen.matches) drawer.current?.close(); };
    wideScreen.addEventListener("change", closeOnWideScreen);
    return () => wideScreen.removeEventListener("change", closeOnWideScreen);
  }, []);
  const name = me?.faceit_nickname || me?.username;
  return (
    <AccountContext.Provider value={account}><RegionalProvider profile={me}>
    <div className="min-h-dvh lg:grid lg:grid-cols-[228px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line bg-[#151618] px-4 py-5 lg:flex">
        <div className="mb-5 px-2">
          <Logo href="/" />
        </div>
        <nav aria-label={t("shell.mobileNav")} className="min-h-0 flex-1 overflow-y-auto p-1">
          <NavList staff={!!me?.is_staff} admin={!!me?.admin_scopes?.length} />
        </nav>
      </aside>

      <dialog
        id="app-drawer"
        ref={drawer}
        aria-label={t("shell.mobileNav")}
        onClick={(event) => { if (event.target === event.currentTarget) closeDrawer(); }}
        className="fixed inset-y-0 left-0 right-auto m-0 h-dvh max-h-none w-72 max-w-full overflow-hidden bg-surface p-0 text-ink backdrop:bg-black/60 lg:hidden"
      >
        <div className="flex h-full flex-col px-4 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-[max(1.25rem,env(safe-area-inset-top))]">
          <div className="mb-6 flex items-center justify-between px-2">
            <Logo />
            <button ref={closeButton} type="button" aria-label={t("shell.closeMenu")} onClick={closeDrawer} className="rounded-lg p-2 hover:bg-elevated"><X size={18} aria-hidden="true" /></button>
          </div>
          <nav aria-label={t("shell.mobileNav")} className="min-h-0 flex-1 overscroll-contain overflow-y-auto p-1">
            <NavList staff={!!me?.is_staff} admin={!!me?.admin_scopes?.length} onNavigate={closeDrawer} />
          </nav>
        </div>
      </dialog>

      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line/60 bg-bg/80 px-4 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))] backdrop-blur sm:flex-nowrap md:px-8">
          <button type="button" aria-label={t("shell.openMenu")} aria-haspopup="dialog" aria-controls="app-drawer"
            onClick={(event) => { event.currentTarget.focus(); drawer.current?.showModal(); closeButton.current?.focus(); }}
            className="rounded-lg p-2 hover:bg-elevated lg:hidden"><Menu size={20} aria-hidden="true" /></button>
          <form role="search" className="relative order-last min-w-0 basis-full sm:order-none sm:max-w-md sm:flex-1" onSubmit={(event) => {
            event.preventDefault();
            const query = String(new FormData(event.currentTarget).get("username") ?? "");
            const href = playerProfilePath(query);
            setInvalidName(!href);
            if (href) router.push(href);
          }}>
            <label htmlFor="q" className="sr-only">{t("shell.searchLabel")}</label>
            <input type="search" name="username" autoComplete="off"
              id="q"
              aria-invalid={invalidName || undefined}
              aria-describedby={invalidName ? "player-search-error" : undefined}
              onChange={() => setInvalidName(false)}
              placeholder={t("shell.search")}
              className="w-full rounded-xl border border-line bg-surface py-2 pl-9 pr-3 text-sm placeholder:text-muted/70 focus:border-primary focus:outline-none"
            />
            <button type="submit" aria-label={t("shell.searchLabel")} className="absolute inset-y-0 left-0 grid w-9 place-items-center rounded-l-xl text-muted hover:text-ink focus-visible:outline-2 focus-visible:outline-primary">
              <Search size={16} aria-hidden="true" />
            </button>
            {invalidName && <p id="player-search-error" role="alert" className="absolute left-0 top-full mt-2 w-max max-w-[min(14rem,70vw)] rounded-lg bg-surface px-2 py-1 text-xs text-error ring-1 ring-line">{t("shell.invalidName")}</p>}
          </form>
          <div className="ml-auto flex items-center gap-2">
            {me && <Link href="/settings#usg" className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/20 bg-amber-400/5 px-2.5 py-1.5 text-xs font-bold tabular-nums text-amber-300"><Coins size={15}/>{me.credits}</Link>}
            <LangSwitch />
            <NotificationBell key={sessionEpoch} />
            {name ? (
              <Link href="/settings" aria-label={t("nav.settings") + " · " + name} className="flex items-center gap-2 rounded-full py-1 pl-1 pr-3 hover:bg-elevated">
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
        <main key={sessionEpoch} id="main" className="mx-auto max-w-[2240px] px-4 py-6 pb-24 md:px-8 lg:pb-6">
          {children}
        </main>
      </div>
      <BottomBar />
    </div>
    </RegionalProvider></AccountContext.Provider>
  );
}
