"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { call } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

type Provider = "steam" | "faceit";
type State = "ready" | "unlinked" | "private" | "absent" | "not_configured" | "unavailable";
type FriendPage = { provider: Provider; state: State; next_offset: number | null; previous_offset: number | null;
  results: { id: string; name: string; profile_url: string; can_compare: boolean; compare_username?: string }[] };

const copy = {
  en: {
    unlinked: "Link your account in Settings.", private: "The provider’s friends list is private.",
    absent: "The provider returned no profiles for this page.", not_configured: "This provider is unavailable on this server.",
    unavailable: "Could not load friends from this provider.", empty: "No friends are visible.",
    linkFaceit: "Link FACEIT to compare Steam friends.",
  },
  ru: {
    unlinked: "Привяжите аккаунт в настройках.", private: "Список друзей на платформе скрыт.",
    absent: "Платформа не вернула профили для этой страницы.", not_configured: "Эта платформа недоступна на сервере.",
    unavailable: "Не удалось загрузить друзей с этой платформы.", empty: "Доступных друзей нет.",
    linkFaceit: "Привяжите FACEIT, чтобы сравнивать друзей из Steam.",
  },
  uz: {
    unlinked: "Hisobingizni sozlamalarda ulang.", private: "Platformadagi doʻstlar roʻyxati yopiq.",
    absent: "Platforma bu sahifa uchun profillarni qaytarmadi.", not_configured: "Bu platforma serverda mavjud emas.",
    unavailable: "Bu platformadan doʻstlarni yuklab boʻlmadi.", empty: "Koʻrinadigan doʻstlar yoʻq.",
    linkFaceit: "Steam doʻstlarini taqqoslash uchun FACEIT hisobini ulang.",
  },
} as const;

export function ProviderFriends({ provider, isCurrent, onCompare, onFaceitCompare, linkFaceit }: {
  provider: Provider; isCurrent: () => boolean; onCompare?: (target: string) => void;
  onFaceitCompare?: (steamId: string) => void; linkFaceit?: boolean;
}) {
  const { lang, t } = useI18n();
  const text = lang === "ru" || lang === "uz" ? copy[lang] : copy.en;
  const name = provider === "steam" ? "Steam" : "FACEIT";
  const [open, setOpen] = useState(false);
  const [offset, setOffset] = useState(0);
  const [attempt, retry] = useState(0);
  const [page, setPage] = useState<FriendPage | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!open || !isCurrent()) return;
    const controller = new AbortController();
    const active = () => !controller.signal.aborted && isCurrent();
    call<FriendPage>(`/auth/friends/providers/${provider}?offset=${offset}`, { signal: controller.signal, cache: "no-store" })
      .then((result) => {
        if (!active()) return;
        if (result?.provider === provider && Array.isArray(result.results)) setPage(result);
        else setError(true);
      }).catch(() => { if (active()) setError(true); });
    return () => controller.abort();
  }, [attempt, isCurrent, offset, open, provider]);

  function load(next: number) {
    if (!isCurrent()) return;
    setPage(null);
    setError(false);
    setOffset(next);
    retry((value) => value + 1);
  }

  if (!isCurrent()) return null;
  const next = page?.next_offset;
  const previous = page?.previous_offset;
  return (
    <details className="min-w-0 rounded-xl border border-line bg-bg/55 px-3 py-2" onToggle={(event) => {
      const expanded = event.currentTarget.open;
      if (expanded) load(0);
      setOpen(expanded);
    }}>
      <summary className="cursor-pointer py-1 text-sm font-semibold text-ink">{name}</summary>
      {open && <div className="space-y-2 py-2">
        {!page && !error && <p role="status" className="text-sm text-muted">{t("fr.loading")}</p>}
        {page && page.state !== "ready" && <p role="status" className="text-sm text-muted">{text[page.state]}</p>}
        {page?.state === "unlinked" && <Link href="/settings" className="text-xs font-semibold text-primary hover:underline">{t("nav.settings")}</Link>}
        {page?.state === "ready" && page.results.length === 0 && <p role="status" className="text-sm text-muted">{text.empty}</p>}
        {linkFaceit && !!page?.results.length && <Link href="/settings" className="text-xs font-semibold text-primary hover:underline">{text.linkFaceit}</Link>}
        {(error || page?.state === "unavailable") && <div className="space-y-1">
          {error && <p role="alert" className="text-sm text-muted">{text.unavailable}</p>}
          <button type="button" onClick={() => load(offset)} className="min-h-9 text-xs font-semibold text-primary hover:underline">{t("fr.retry")}</button>
        </div>}
        {!!page?.results.length && <ul className="max-h-44 space-y-1 overflow-y-auto">
          {page.results.map((friend) => {
            const target = friend.can_compare && (provider === "steam" ? friend.compare_username : friend.name);
            const selectable = provider === "steam" && onFaceitCompare;
            return <li key={friend.id} className="flex min-w-0 items-center gap-1 rounded-lg px-1.5 hover:bg-surface">
              {selectable ? <>
                <button type="button" className="flex min-h-10 min-w-0 flex-1 items-center justify-between gap-2 rounded-lg pr-1 text-left text-sm font-medium hover:text-primary"
                  aria-label={`${t("cmp.run")} · FACEIT · ${friend.name}`} onClick={() => { if (isCurrent()) onFaceitCompare(friend.id); }}>
                  <span className="truncate">{friend.name}</span><span className="shrink-0 text-[10px] font-semibold text-primary">FACEIT</span>
                </button>
                <a href={friend.profile_url} target="_blank" rel="noopener noreferrer" aria-label={`${t("fr.view")} · ${friend.name}`}
                  className="grid size-9 shrink-0 place-items-center rounded-lg text-muted hover:bg-surface hover:text-primary">
                  <ArrowUpRight size={15} aria-hidden="true" />
                </a>
              </> : <a href={friend.profile_url} target="_blank" rel="noopener noreferrer" className="flex min-h-10 min-w-0 flex-1 items-center gap-1 text-sm font-medium hover:underline">
                <span className="truncate">{friend.name}</span><ArrowUpRight size={13} className="shrink-0" aria-hidden="true" />
              </a>}
              {target && onCompare && <button type="button" className="min-h-10 shrink-0 px-2 text-xs font-semibold text-primary hover:underline"
                onClick={() => { if (isCurrent()) onCompare(target); }}>{t(provider === "steam" && selectable ? "an.career" : "cmp.run")}</button>}
            </li>;
          })}
        </ul>}
        {(typeof previous === "number" || typeof next === "number") && <div className="flex flex-wrap gap-3 text-xs font-semibold text-primary">
          {typeof previous === "number" && <button type="button" className="min-h-9 hover:underline" onClick={() => load(previous)}>{t("lb.prev")}</button>}
          {typeof next === "number" && <button type="button" className="min-h-9 hover:underline" onClick={() => load(next)}>{t("lb.next")}</button>}
        </div>}
      </div>}
    </details>
  );
}
