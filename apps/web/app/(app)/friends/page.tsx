"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Shield } from "lucide-react";
import { FriendActivity, friendActionClass } from "@/components/FriendActivity";
import { answerFriend, blockUser, getBlockedUsers, getFriends, getToken, removeFriend, requestFriend, SESSION_CHANGED, TOKEN_KEY, unblockUser, type BlockedUser, type BlockTarget, type FriendsData } from "@/lib/api";
import { watchFriendSession, type FriendSession } from "@/lib/friend-session";
import { useT } from "@/lib/i18n";

const primary = "rounded-lg bg-primary px-3 py-2 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50";
const field = "min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none";
const dangerous = `${friendActionClass} hover:border-error hover:text-error`;

type Load<T> = { generation: number; data: T | null };
type BlockConfirmation = { label: string; target: BlockTarget };

export default function FriendsPage() {
  const t = useT();
  const [session, setSession] = useState<FriendSession>();
  useEffect(() => {
    const watcher = watchFriendSession(getToken, setSession);
    const sync = () => watcher.sync();
    const changed = () => watcher.sync(true);
    const storage = (event: StorageEvent) => {
      if (event.key === TOKEN_KEY || event.key === null) changed();
    };
    window.addEventListener("storage", storage);
    window.addEventListener("focus", sync);
    window.addEventListener(SESSION_CHANGED, changed);
    document.addEventListener("visibilitychange", sync);
    sync();
    return () => {
      watcher.dispose();
      window.removeEventListener("storage", storage);
      window.removeEventListener("focus", sync);
      window.removeEventListener(SESSION_CHANGED, changed);
      document.removeEventListener("visibilitychange", sync);
    };
  }, []);

  if (!session) return <p className="card p-6 text-muted" role="status">{t("fr.loading")}</p>;
  if (!session.signedIn || !session.isCurrent()) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  return <FriendsSession key={session.revision} isCurrent={session.isCurrent} />;
}

function FriendsSession({ isCurrent }: Pick<FriendSession, "isCurrent">) {
  const t = useT();
  const [expired, setExpired] = useState(false);
  const [generation, setGeneration] = useState(0);
  const [contacts, setContacts] = useState<Load<FriendsData>>();
  const [blocked, setBlocked] = useState<Load<BlockedUser[]>>();
  const [name, setName] = useState("");
  const [blockName, setBlockName] = useState("");
  const [confirm, setConfirm] = useState<BlockConfirmation | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const confirmRef = useRef<HTMLDivElement>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const liveContacts = contacts?.generation === generation ? contacts : undefined;
  const liveBlocked = blocked?.generation === generation ? blocked : undefined;
  const d = liveContacts?.data;

  const reload = () => setGeneration((current) => current + 1);
  useEffect(() => {
    if (!isCurrent()) return;
    const controller = new AbortController();
    const live = () => isCurrent() && !controller.signal.aborted;
    const fail = (error: unknown) => {
      if (live() && typeof error === "object" && error !== null && "status" in error && error.status === 401) setExpired(true);
    };
    getFriends(controller.signal)
      .then((data) => { if (live()) setContacts({ generation, data }); })
      .catch((error) => { if (live()) setContacts({ generation, data: null }); fail(error); });
    getBlockedUsers(controller.signal)
      .then((result) => { if (live()) setBlocked({ generation, data: result.results }); })
      .catch((error) => { if (live()) setBlocked({ generation, data: null }); fail(error); });
    return () => controller.abort();
  }, [generation, isCurrent]);

  useEffect(() => {
    if (confirm) confirmRef.current?.focus();
  }, [confirm]);

  async function act(request: () => Promise<string | void>) {
    if (pending.current || !isCurrent()) return;
    pending.current = true;
    setBusy(true);
    setMsg(null);
    try {
      const message = await request();
      if (message && isCurrent()) setMsg({ ok: true, text: message });
    } catch {
      if (isCurrent()) setMsg({ ok: false, text: t("fr.actionFailed") });
    } finally {
      pending.current = false;
      if (isCurrent()) {
        reload();
        setBusy(false);
      }
    }
  }

  function add(event: FormEvent) {
    event.preventDefault();
    const username = name.trim();
    if (!username) return;
    void act(async () => {
      const result = await requestFriend(username);
      if (isCurrent()) setName("");
      return t(result.status === "friends" ? "fr.nowFriends" : "fr.sent");
    });
  }

  function askBlock(label: string, target: BlockTarget) {
    if (!pending.current && isCurrent() && label) setConfirm({ label, target });
  }

  function loadNotice<T>(result: Load<T> | undefined) {
    return result ? (
      <div className="mt-2 space-y-2">
        <p role="alert" className="text-sm text-error">{t("fr.loadFailed")}</p>
        <button type="button" onClick={reload} disabled={busy} className={friendActionClass}>{t("fr.retry")}</button>
      </div>
    ) : <p role="status" className="mt-2 text-sm text-muted">{t("fr.loading")}</p>;
  }

  if (expired || !isCurrent()) return <p className="card p-6 text-muted">{t("an.signin")}</p>;

  const person = ({ name: label, username }: { name: string; username: string }) => (
    <span className="min-w-0 flex-1 break-words font-medium">{label} <span className="text-xs text-muted">@{username}</span></span>
  );
  const blockButton = ({ username, user_id }: { username: string; user_id: number }) => (
    <button type="button" onClick={() => askBlock(username, { user_id })} disabled={busy}
      aria-label={t("fr.blockConfirm", { username })} className={dangerous}>{t("fr.block")}</button>
  );

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("nav.friends")}</h1>
        <p className="text-sm text-muted">{t("fr.lead")}</p>
      </header>

      <section aria-labelledby="add" className="card p-5">
        <h2 id="add" className="font-semibold">{t("fr.addByName")}</h2>
        <form onSubmit={add} className="mt-3 flex flex-wrap gap-2">
          <input value={name} onChange={(event) => setName(event.target.value)} aria-label={t("fr.username")} placeholder={t("fr.username")}
            maxLength={40} autoCapitalize="none" spellCheck={false} className={field} />
          <button disabled={busy || !name.trim()} className={primary}>{t("fr.send")}</button>
        </form>
        {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-2 text-sm ${msg.ok ? "text-success" : "text-error"}`}>{msg.text}</p>}
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-6">
          {!!d?.incoming.length && (
            <section aria-labelledby="inc" className="card-glow p-5">
              <h2 id="inc" className="font-semibold">{t("fr.requests")}</h2>
              <ul className="mt-2 divide-y divide-line">
                {d.incoming.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center gap-2 py-3 text-sm">
                    {person(r)}
                    <button type="button" disabled={busy} onClick={() => void act(async () => { await answerFriend(r.id, true); })} className={primary}>{t("fr.accept")}</button>
                    <button type="button" disabled={busy} onClick={() => void act(async () => { await answerFriend(r.id, false); })} className={friendActionClass}>{t("fr.decline")}</button>
                    {blockButton(r)}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section aria-labelledby="lst" className="card p-5">
            <h2 id="lst" className="font-semibold">{t("fr.list")}</h2>
            {!d ? loadNotice(liveContacts) : d.friends.length === 0 ? <p className="mt-2 text-sm text-muted">{t("fr.none")}</p> : (
              <ul className="mt-2 divide-y divide-line">
                {d.friends.map((f) => (
                  <li key={f.user_id} className="flex flex-wrap items-center gap-2 py-3 text-sm">
                    {person(f)}
                    <Link href={`/players/${encodeURIComponent(f.username)}`} className="px-2 py-2 text-sm text-primary hover:underline">{t("fr.view")}</Link>
                    <button type="button" disabled={busy} onClick={() => void act(() => removeFriend(f.user_id).then(() => undefined))} className={friendActionClass}>{t("fr.remove")}</button>
                    {blockButton(f)}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {!!d?.outgoing.length && (
            <section aria-labelledby="out" className="card p-5">
              <h2 id="out" className="font-semibold">{t("fr.sentTitle")}</h2>
              <ul className="mt-2 divide-y divide-line">
                {d.outgoing.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center gap-2 py-3 text-sm">
                    {person(r)}
                    <button type="button" disabled={busy} onClick={() => void act(() => removeFriend(r.user_id).then(() => undefined))} className={friendActionClass}>{t("fr.cancel")}</button>
                    {blockButton(r)}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <div className="min-w-0 space-y-6">
          <section aria-labelledby="blocks" className="card p-5">
            <h2 id="blocks" className="flex items-center gap-2 font-semibold"><Shield size={18} className="text-primary" aria-hidden="true" />{t("fr.blocks")}</h2>
            <form onSubmit={(event) => { event.preventDefault(); const username = blockName.trim(); askBlock(username, { username }); }} className="mt-3 space-y-2">
              <label htmlFor="block-username" className="block text-sm text-muted">{t("fr.blockByName")}</label>
              <div className="flex flex-wrap gap-2">
                <input id="block-username" value={blockName} onChange={(event) => setBlockName(event.target.value)}
                  maxLength={150} autoCapitalize="none" spellCheck={false} className={field} />
                <button disabled={busy || !blockName.trim()} className={dangerous}>{t("fr.block")}</button>
              </div>
            </form>
            {confirm && (
              <div ref={confirmRef} tabIndex={-1} role="group" aria-labelledby="block-confirmation-heading"
                className="mt-3 space-y-2 rounded-lg border border-error/50 p-3 focus-visible:outline-2 focus-visible:outline-error">
                <p id="block-confirmation-heading" className="break-words font-semibold">{t("fr.blockConfirm", { username: confirm.label })}</p>
                <p className="text-sm text-muted">{t("fr.blockHelp")}</p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={busy} className={primary} onClick={() => void act(async () => {
                    const blockedUser = await blockUser(confirm.target);
                    if (isCurrent()) {
                      setConfirm(null);
                      setBlockName("");
                    }
                    return t("fr.blocked", { username: blockedUser.username });
                  })}>{t("fr.block")}</button>
                  <button type="button" disabled={busy} className={friendActionClass} onClick={() => setConfirm(null)}>{t("fr.cancel")}</button>
                </div>
              </div>
            )}
            {!liveBlocked?.data ? loadNotice(liveBlocked) : liveBlocked.data.length ? (
              <ul className="mt-3 divide-y divide-line">
                {liveBlocked.data.map((row) => (
                  <li key={row.id} className="flex flex-wrap items-center gap-2 py-3 text-sm">
                    {person(row)}
                    <button type="button" disabled={busy} className={friendActionClass} onClick={() => void act(async () => {
                      await unblockUser(row.id);
                      return t("fr.unblocked", { username: row.username });
                    })}>{t("fr.unblock")}</button>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-2 text-sm text-muted">{t("fr.noneBlocked")}</p>}
          </section>
          {!busy && <FriendActivity key={generation} isCurrent={isCurrent} />}
        </div>
      </div>
    </div>
  );
}
