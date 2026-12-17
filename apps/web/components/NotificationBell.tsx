"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import { getNotifications, getToken, markNotificationsRead, type Notif } from "@/lib/api";
import { createLiveRefresh, subscribeLive } from "@/lib/live";
import { useT } from "@/lib/i18n";

const POLL_MS = 30_000;

/** Header bell with live invalidation and visible-tab polling. */
export function NotificationBell() {
  const t = useT();
  const format = useRegionalFormats();
  const [items, setItems] = useState<Notif[]>([]);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false); // the token lives in localStorage: render nothing until the client has mounted, so server and client markup agree
  useEffect(() => setMounted(true), []);
  const box = useRef<HTMLDivElement>(null);

  const load = useRef<(() => void) | null>(null);
  const revision = useRef(0);
  useEffect(() => {
    const token = getToken();
    if (!token) return;
    const updates = createLiveRefresh({
      visible: () => !document.hidden && getToken() === token,
      fallbackMs: POLL_MS,
      liveMs: 120_000,
      async refresh(signal) {
        const version = revision.current;
        const r = await getNotifications(signal);
        if (!signal.aborted && getToken() === token && version === revision.current) {
          setItems(r.results);
          setUnread(r.unread);
        }
        return POLL_MS;
      },
    });
    load.current = updates.wake;
    const unsubscribe = subscribeLive((event) => updates.onLive(event, "notifications"));
    updates.wake();
    document.addEventListener("visibilitychange", updates.wake);
    return () => {
      load.current = null;
      updates.close();
      unsubscribe();
      document.removeEventListener("visibilitychange", updates.wake);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  if (!mounted || !getToken()) return null;
  const text = (n: Notif) => t(`notif.${n.kind}` as never, { ...n.data, map: String(n.data.map ?? "").replace("de_", ""),
    ...(n.data.role ? { role: t(`tm.role.${n.data.role}` as never) } : {}) });
  const markRead = async (selection: { all: true } | { read: number[] }) => {
    const token = getToken();
    if (!token) return;
    const version = ++revision.current;
    try {
      const r = await markNotificationsRead(selection);
      if (getToken() !== token || version !== revision.current) return;
      revision.current++;
      setUnread(r.unread);
      setItems((xs) => xs.map((x) => ("all" in selection || selection.read.includes(x.id)) ? { ...x, read: true } : x));
    } catch { /* Keep the server state until it can be fetched again. */ }
    finally { load.current?.(); }
  };

  return (
    <div ref={box} className="relative">
      <button aria-label={t("shell.notifications")} aria-expanded={open} aria-haspopup="true" onClick={() => { setOpen((o) => !o); load.current?.(); }}
        className="relative rounded-full p-2 text-muted hover:bg-elevated hover:text-ink">
        <Bell size={18} />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 grid min-w-[16px] place-items-center rounded-full bg-error px-1 text-[10px] font-bold leading-4 text-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-2xl border border-line bg-surface shadow-xl">
          <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
            <p className="text-sm font-semibold">{t("shell.notifications")}</p>
            {unread > 0 && <button onClick={() => void markRead({ all: true })} className="text-xs text-primary hover:underline">{t("notif.readAll")}</button>}
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {items.map((n) => (
              <li key={n.id}>
                <Link href={n.url || "#"} onClick={() => { setOpen(false); if (!n.read) void markRead({ read: [n.id] }); }}
                  className={`flex gap-3 px-4 py-3 text-sm hover:bg-elevated ${n.read ? "text-muted" : "text-ink"}`}>
                  <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-primary"}`} />
                  <span>
                    {text(n)}
                    <span className="block text-[11px] text-muted">{format.date(n.created_at)}</span>
                  </span>
                </Link>
              </li>
            ))}
            {!items.length && <li className="px-4 py-6 text-center text-sm text-muted">{t("notif.empty")}</li>}
          </ul>
          <Link href="/settings#notifications" onClick={() => setOpen(false)} className="block border-t border-line px-4 py-2.5 text-xs text-muted hover:text-ink">{t("notif.settings")}</Link>
        </div>
      )}
    </div>
  );
}
