"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { answerFriend, getFriends, getToken, removeFriend, requestFriend, type FriendsData } from "@/lib/api";
import { useT } from "@/lib/i18n";

export default function FriendsPage() {
  const t = useT();
  const [d, setD] = useState<FriendsData | null>(null);
  const [anon, setAnon] = useState(false);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const load = useCallback(() => {
    if (!getToken()) return setAnon(true);
    getFriends().then(setD).catch(() => setAnon(true));
  }, []);
  useEffect(load, [load]);
  const fail = (e: Error) => setMsg({ ok: false, text: e.message });
  if (anon) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (!d) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const add = (e: React.FormEvent) => {
    e.preventDefault();
    requestFriend(name.trim())
      .then((r) => { setMsg({ ok: true, text: t(r.status === "friends" ? "fr.nowFriends" : "fr.sent") }); setName(""); load(); })
      .catch(fail);
  };
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("nav.friends")}</h1>
        <p className="text-sm text-muted">{t("fr.lead")}</p>
      </header>

      <section aria-labelledby="add" className="card p-5">
        <h2 id="add" className="font-semibold">{t("fr.addByName")}</h2>
        <form onSubmit={add} className="mt-3 flex gap-2">
          <input value={name} onChange={(e) => setName(e.target.value)} aria-label={t("fr.username")} placeholder={t("fr.username")} maxLength={40}
            className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none" />
          <button disabled={!name.trim()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("fr.send")}</button>
        </form>
        {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-2 text-sm ${msg.ok ? "text-success" : "text-error"}`}>{msg.text}</p>}
      </section>

      {d.incoming.length > 0 && (
        <section aria-labelledby="inc" className="card-glow p-5">
          <h2 id="inc" className="font-semibold">{t("fr.requests")}</h2>
          <ul className="mt-2 divide-y divide-line">
            {d.incoming.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
                <span className="flex-1 font-medium">{r.name}</span>
                <button onClick={() => answerFriend(r.id, true).then(load).catch(fail)} className="rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white">{t("fr.accept")}</button>
                <button onClick={() => answerFriend(r.id, false).then(load).catch(fail)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("fr.decline")}</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="lst" className="card p-5">
        <h2 id="lst" className="font-semibold">{t("fr.list")}</h2>
        {d.friends.length === 0 ? <p className="mt-2 text-sm text-muted">{t("fr.none")}</p> : (
          <ul className="mt-2 divide-y divide-line">
            {d.friends.map((f) => (
              <li key={f.user_id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
                <span className="flex-1 font-medium">{f.name}</span>
                <Link href={`/players/${encodeURIComponent(f.username)}`} className="text-xs text-primary hover:underline">{t("fr.view")}</Link>
                <button onClick={() => removeFriend(f.user_id).then(load).catch(fail)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("fr.remove")}</button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {d.outgoing.length > 0 && (
        <section aria-labelledby="out" className="card p-5">
          <h2 id="out" className="font-semibold">{t("fr.sentTitle")}</h2>
          <ul className="mt-2 divide-y divide-line">
            {d.outgoing.map((r) => (
              <li key={r.id} className="flex items-center gap-3 py-2.5 text-sm">
                <span className="flex-1">{r.name}</span>
                <button onClick={() => removeFriend(r.user_id).then(load).catch(fail)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("fr.cancel")}</button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
