"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import { useCallback, useEffect, useRef, useState } from "react";
import { Map } from "lucide-react";
import { getFriendFeed, type FriendFeed } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { appendFriendFeed } from "@/lib/friend-feed";
import { useI18n } from "@/lib/i18n";

export const friendActionClass = "rounded-lg border border-line px-3 py-2 text-sm hover:border-primary focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50";

export function FriendActivity({ isCurrent }: { isCurrent: () => boolean }) {
  const { t } = useI18n();
  const format = useRegionalFormats();
  const active = useRef<AbortController | null>(null);
  const [feed, setFeed] = useState<FriendFeed | null>(null);
  const [busy, setBusy] = useState(true);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async (before: number | null) => {
    if (active.current || !isCurrent()) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setFailed(false);
    try {
      const page = await getFriendFeed(before, controller.signal);
      if (isCurrent() && !controller.signal.aborted) setFeed((current) => appendFriendFeed(before === null ? [] : current?.results ?? [], page, before));
    } catch {
      if (isCurrent() && !controller.signal.aborted) setFailed(true);
    } finally {
      if (active.current === controller) {
        active.current = null;
        if (isCurrent()) setBusy(false);
      }
    }
  }, [isCurrent]);

  useEffect(() => {
    void load(null);
    return () => {
      active.current?.abort();
      active.current = null;
    };
  }, [load]);

  return (
    <section aria-labelledby="friend-activity-heading" aria-busy={busy} className="card p-5">
      <h2 id="friend-activity-heading" className="font-semibold">{t("fr.activity")}</h2>
      {feed?.results.length ? (
        <ul className="mt-2 divide-y divide-line">
          {feed.results.map((row) => {
            const timestamp = new Date(row.played_at);
            return <li key={row.id} className="flex items-start gap-3 py-3 text-sm">
              <Map size={18} className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="break-words font-medium">{row.name} <span className="text-xs text-muted">@{row.username}</span></p>
                <p className="mt-0.5 text-muted">{t("fr.played", { map: mapLabel(row.map_name) })}</p>
              </div>
              {Number.isFinite(timestamp.getTime()) && <time dateTime={row.played_at} className="shrink-0 text-xs text-muted">
                {format.date(timestamp, { dateStyle: "medium" })}
              </time>}
            </li>;
          })}
        </ul>
      ) : feed && <p className="mt-2 text-sm text-muted">{t("fr.noActivity")}</p>}
      {busy && <p role="status" className="mt-2 text-sm text-muted">{t("fr.feedLoading")}</p>}
      {failed && <p role="alert" className="mt-2 text-sm text-error">{t("fr.loadFailed")}</p>}
      {(failed || (feed && feed.next_before !== null)) && (
        <button type="button" onClick={() => void load(feed?.next_before ?? null)} disabled={busy} className={`mt-3 ${friendActionClass}`}>
          {t(failed ? "fr.retry" : "fr.loadMore")}
        </button>
      )}
    </section>
  );
}
