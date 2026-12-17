"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { getMe, getPublicProfile, getToken, requestFriend, type PublicProfile } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { playerNameFromSegment } from "@/lib/player-navigation";

export default function PlayerPage() {
  const { name } = useParams<{ name: string }>();
  const t = useT();
  const username = playerNameFromSegment(name);
  if (!username) return <p className="card p-6 text-muted" role="status">{t("pp.private")}</p>;
  return <PlayerProfile key={username} username={username} />;
}

function PlayerProfile({ username }: { username: string }) {
  const t = useT();
  const format = useRegionalFormats();
  const f = (value: number | null | undefined, digits = 2) => value == null ? "—" :
    format.number(value, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const [p, setP] = useState<PublicProfile | "loading" | "missing" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [mine, setMine] = useState<string | null>(null);
  const [fmsg, setFmsg] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    getPublicProfile(username, controller.signal).then((profile) => {
      if (!controller.signal.aborted) setP(profile?.sections ? profile : "error");
    }).catch((error: { status?: number }) => {
      if (!controller.signal.aborted) setP(error?.status === 404 ? "missing" : "error");
    });
    return () => controller.abort();
  }, [username, attempt]);
  useEffect(() => { if (getToken()) getMe().then((m) => setMine(m.username)).catch(() => {}); }, []);
  if (p === "loading" || p === "missing") return <p className="card p-6 text-muted" role="status">{t(p === "loading" ? "mp.loading" : "pp.private")}</p>;
  if (p === "error") return (
    <div className="card space-y-3 p-6">
      <p className="text-error" role="alert">{t("pp.error")}</p>
      <button type="button" className="rounded-lg border border-primary px-3 py-1.5 text-sm font-semibold text-primary hover:bg-primary/10"
        onClick={() => { setP("loading"); setAttempt((previous) => previous + 1); }}>{t("cb.retry")}</button>
    </div>
  );
  const s = p.stats;
  return (
    <div className="space-y-6">
      <header className="card-glow flex flex-wrap items-center gap-4 p-5">
        <span className="grid h-14 w-14 place-items-center rounded-full bg-gradient-to-br from-cyan to-primary text-lg font-bold uppercase text-bg" aria-hidden="true">{p.username.slice(0, 2)}</span>
        <div className="min-w-0 flex-auto [overflow-wrap:anywhere]">
          <h1 className="text-2xl font-bold">{p.faceit_nickname || p.username}</h1>
          <p className="text-sm text-muted">
            {t("pp.joined", { d: format.date(p.joined, { dateStyle: "medium" }) })}
            {p.steam_id && <> · Steam <span className="font-mono">{p.steam_id}</span></>}
          </p>
        </div>
        {mine && mine.toLowerCase() !== p.username.toLowerCase() && (
          <div className="ml-auto text-right">
            <button onClick={() => requestFriend(p.username).then((r) => setFmsg(t(r.status === "friends" ? "fr.nowFriends" : "fr.sent"))).catch((e) => setFmsg(e.message))}
              className="rounded-lg border border-primary px-3 py-1.5 text-sm font-semibold text-primary hover:bg-primary/10">{t("fr.add")}</button>
            {fmsg && <p role="status" className="mt-1 text-xs text-muted">{fmsg}</p>}
          </div>
        )}
      </header>

      {p.sections.stats ? (s && (
        <section aria-labelledby="pst" className="space-y-3">
          <h2 id="pst" className="text-lg font-bold">{t("pp.stats")}</h2>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {([[t("an.rating"), f(s.rating)], ["K/D", f(s.kd)], ["ADR", f(s.adr, 1)], ["KAST", s.kast_pct === null ? "—" : `${f(s.kast_pct, 1)}%`], [t("an.matches"), format.number(s.matches)]] as const).map(([l, v]) => (
              <div key={l} className="card p-4"><p className="font-mono text-2xl font-bold leading-none">{v}</p><p className="mt-1.5 text-sm text-muted">{l}</p></div>
            ))}
          </div>
        </section>
      )) : <p className="text-sm text-muted">{t("pp.statsOff")}</p>}

      {p.matches && p.matches.length > 0 && (
        <section aria-labelledby="pm" className="space-y-3">
          <h2 id="pm" className="text-lg font-bold">{t("pp.recent")}</h2>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <tbody className="divide-y divide-line font-mono">
                {p.matches.map((m, i) => (
                  <tr key={i}>
                    <th scope="row" className="px-4 py-2.5 text-left font-sans font-semibold">{mapLabel(m.map)}</th>
                    <td className="px-4 py-2.5 text-muted">{format.date(m.at, { dateStyle: "medium" })}</td>
                    <td className={`px-4 py-2.5 font-sans font-semibold ${m.result === "win" ? "text-success" : m.result === "loss" ? "text-error" : "text-muted"}`}>
                      {m.result ? t(`an.${m.result}` as never) : "?"}{m.score ? ` ${m.score[0]}–${m.score[1]}` : ""}
                    </td>
                    <td className="px-4 py-2.5">{m.kills}/{m.deaths}/{m.assists}</td>
                    <td className="px-4 py-2.5">{f(m.rating)}</td>
                    <td className="px-4 py-2.5 font-sans text-xs text-muted">{m.verification === "unverified" ? t("pp.unver") : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {p.highlights && p.highlights.length > 0 && (
        <section aria-labelledby="ph" className="space-y-3">
          <h2 id="ph" className="text-lg font-bold">{t("pp.clips")}</h2>
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {p.highlights.map((h, i) => (
              <li key={i} className="card overflow-hidden">
                <video src={`${h.clip_url}#t=0.6`} controls preload="metadata" className="aspect-video w-full bg-black" />
                <p className="p-3 text-sm text-muted">{mapLabel(h.map)} · R{h.round}{h.seconds ? ` · ${Math.round(h.seconds)}s` : ""}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
