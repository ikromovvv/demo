"use client";

import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Activity, ArrowUpRight, ChartNoAxesCombined, Clapperboard, Crosshair, History, Shield, Swords, UserPlus } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { call, getPublicProfile, getToken, type PublicProfile } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { playerNameFromSegment } from "@/lib/player-navigation";
import { matchDateOptions } from "@/lib/regional";

export default function PlayerPage() {
  const { name } = useParams<{ name: string }>();
  const { sessionEpoch } = useAccount();
  const t = useT();
  const username = playerNameFromSegment(name);
  if (!username) return <p className="card p-6 text-muted" role="status">{t("pp.private")}</p>;
  return <PlayerProfile key={`${username}:${sessionEpoch}`} username={username} />;
}

function PlayerProfile({ username }: { username: string }) {
  const t = useT();
  const { profile: viewer, ownsSession } = useAccount();
  const format = useRegionalFormats();
  const f = (value: number | null | undefined, digits = 2) => value == null ? "—" :
    format.number(value, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const [result, setResult] = useState<{ profile: PublicProfile; token: string | null } | "loading" | "missing" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [fmsg, setFmsg] = useState("");
  const [sending, setSending] = useState(false);
  const scope = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    scope.current = controller;
    const token = getToken();
    const active = () => !controller.signal.aborted && getToken() === token;
    getPublicProfile(username, controller.signal).then((profile) => {
      if (active()) setResult(profile?.sections ? { profile, token } : "error");
    }).catch((error: { status?: number }) => {
      if (active()) setResult(error?.status === 404 ? "missing" : "error");
    });
    return () => controller.abort();
  }, [username, attempt]);
  const p = typeof result === "string" ? result : getToken() === result.token ? result.profile : "loading";
  if (p === "loading" || p === "missing") return <p className="card p-6 text-muted" role="status">{t(p === "loading" ? "mp.loading" : "pp.private")}</p>;
  if (p === "error") return (
    <div className="card space-y-3 p-6">
      <p className="text-error" role="alert">{t("pp.error")}</p>
      <button type="button" className="rounded-lg border border-primary px-3 py-1.5 text-sm font-semibold text-primary hover:bg-primary/10"
        onClick={() => { setResult("loading"); setAttempt((previous) => previous + 1); }}>{t("cb.retry")}</button>
    </div>
  );
  const s = p.stats;
  const token = typeof result === "string" ? null : result.token;
  const canAdd = Boolean(token && ownsSession(token) && viewer && viewer.username.toLowerCase() !== p.username.toLowerCase());
  const targetName = p.username;
  const showMatches = p.sections.matches && Boolean(p.matches?.length);
  const showClips = p.sections.highlights && Boolean(p.highlights?.length);
  const faceit = p.faceit_nickname?.trim();
  const steam = p.steam_id && /^\d{17}$/.test(p.steam_id) ? p.steam_id : null;
  const percent = (value: number | null) => value == null ? "—"
    : format.number(value / 100, { style: "percent", maximumFractionDigits: 1 });
  async function addFriend() {
    const request = scope.current;
    if (sending || !request || request.signal.aborted || !token || !ownsSession(token)) return;
    setSending(true);
    setFmsg("");
    const active = () => !request.signal.aborted && ownsSession(token);
    try {
      const response = await call<{ status: "sent" | "friends" }>("/auth/friends/request", {
        method: "POST",
        headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ username: targetName }),
      });
      if (active()) setFmsg(t(response.status === "friends" ? "fr.nowFriends" : "fr.sent"));
    } catch (error) {
      if (active()) setFmsg(error instanceof Error ? error.message : t("pp.error"));
    } finally {
      if (active()) setSending(false);
    }
  }
  return (
    <div className="space-y-6">
      <header className="relative isolate overflow-hidden rounded-3xl border border-[#44362f] bg-[#1b1c1e] p-5 sm:p-7">
        <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_right,#693a1d44,transparent_58%),radial-gradient(ellipse_at_top_left,#8c411c44,transparent_75%)]" />
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-center gap-4">
            <span className="grid size-14 shrink-0 place-items-center rounded-2xl border border-primary/45 bg-primary/20 text-xl font-bold uppercase text-[#ffbb97] sm:size-18"
              aria-hidden="true">{Array.from(p.username).slice(0, 2).join("")}</span>
            <div className="min-w-0 [overflow-wrap:anywhere]">
              <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{faceit || p.username}</h1>
              {faceit && faceit !== p.username && <p className="mt-0.5 text-xs text-[#e8d9d2]">@{p.username}</p>}
              <p className="mt-1 text-sm text-muted">{t("pp.joined", { d: format.date(p.joined, matchDateOptions(format.locale)) })}</p>
            </div>
          </div>
          {canAdd && (
            <div className="text-right">
              <button type="button" onClick={addFriend} disabled={sending}
                className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-primary/50 bg-primary/15 px-3 text-sm font-semibold text-ink hover:bg-primary/25 disabled:opacity-60">
                <UserPlus size={16} aria-hidden="true" /> {t("fr.add")}
              </button>
              {fmsg && <p role="status" className="mt-1 text-xs text-muted">{fmsg}</p>}
            </div>
          )}
        </div>
        {(steam || faceit && /[a-z0-9]/i.test(faceit)) && (
          <div className="mt-5 flex flex-wrap gap-2 border-t border-white/10 pt-3">
            {steam && <a href={`https://steamcommunity.com/profiles/${steam}`} target="_blank" rel="noopener noreferrer"
              className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-line bg-bg/55 px-3 text-sm font-medium hover:border-cyan">Steam <ArrowUpRight size={14} aria-hidden="true" /></a>}
            {faceit && /[a-z0-9]/i.test(faceit) && <a href={`https://www.faceit.com/en/players/${encodeURIComponent(faceit)}`} target="_blank" rel="noopener noreferrer"
              className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-line bg-bg/55 px-3 text-sm font-medium hover:border-cyan">FACEIT <ArrowUpRight size={14} aria-hidden="true" /></a>}
          </div>
        )}
      </header>

      {(showMatches || showClips) && <nav aria-label={t("fr.view")} className="flex flex-wrap gap-2 text-sm">
        {showMatches && <a href="#pm" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-surface px-3 hover:border-primary">
          <History size={16} className="text-[#ffa77c]" aria-hidden="true" /> {t("pp.recent")}
        </a>}
        {showClips && <a href="#ph" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-surface px-3 hover:border-primary">
          <Clapperboard size={16} className="text-cyan" aria-hidden="true" /> {t("pp.clips")}
        </a>}
      </nav>}

      {p.sections.stats ? (
        <section aria-labelledby="pst" className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-1">
            <h2 id="pst" className="text-xl font-semibold">{t("pp.stats")}</h2>
            {s && p.rating_formula && <p className="text-xs text-muted">{t("an.formula", { f: p.rating_formula })}</p>}
          </div>
          {s ? <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            {([[t("an.rating"), f(s.rating), Activity], ["K/D", f(s.kd), Swords], ["ADR", f(s.adr, 1), Crosshair], ["KAST", percent(s.kast_pct), Shield], [t("an.matches"), format.number(s.matches), ChartNoAxesCombined]] as const).map(([label, value, Icon]) => (
              <div key={label} className="rounded-2xl border border-line bg-surface/85 p-4">
                <span className="mb-3 grid size-8 place-items-center rounded-lg bg-primary/14 text-[#ffa77c]"><Icon size={16} aria-hidden="true" /></span>
                <dt className="text-xs text-muted">{label}</dt>
                <dd className="mt-1 font-mono text-xl font-semibold leading-none tabular-nums sm:text-2xl">{value}</dd>
              </div>
            ))}
          </dl> : <p className="card p-4 text-sm text-muted">{t("lb.unavailable")}</p>}
        </section>
      ) : <p className="flex items-center gap-2 rounded-2xl border border-line bg-surface/75 p-4 text-sm text-muted">
        <Shield size={17} className="shrink-0 text-[#ffa77c]" aria-hidden="true" /> {t("pp.statsOff")}
      </p>}

      {showMatches && p.matches && (
        <section aria-labelledby="pm" className="space-y-3">
          <h2 id="pm" className="scroll-mt-24 text-xl font-semibold">{t("pp.recent")}</h2>
          <div className="overflow-hidden rounded-2xl border border-line bg-surface/75">
            <ul className="divide-y divide-line">
                {p.matches.map((m, i) => (
                  <li key={i} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 text-sm">
                    <div>
                      <p className="font-semibold">{mapLabel(m.map) || "—"}</p>
                      <p className="text-xs text-muted">{format.date(m.at, matchDateOptions(format.locale))}
                        {m.verification === "unverified" && <> · {t("pp.unver")}</>}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                      <span className={`font-semibold ${m.result === "win" ? "text-success" : m.result === "loss" ? "text-error" : "text-muted"}`}>
                        {m.result ? t(`an.${m.result}`) : "—"}
                        {m.score?.length === 2 && m.score.every(Number.isFinite) && <> <span className="font-mono">{m.score.join("–")}</span></>}
                      </span>
                      {p.sections.stats && <dl className="flex gap-3 text-xs">
                        <div><dt className="text-muted">{t("ml.colKda")}</dt><dd className="font-mono">
                          {m.kills == null || m.deaths == null || m.assists == null ? "—" : `${m.kills}/${m.deaths}/${m.assists}`}
                        </dd></div>
                        <div><dt className="text-muted">{t("an.rating")}</dt><dd className="font-mono">{f(m.rating)}</dd></div>
                      </dl>}
                    </div>
                  </li>
                ))}
            </ul>
          </div>
        </section>
      )}

      {showClips && p.highlights && (
        <section aria-labelledby="ph" className="space-y-3">
          <h2 id="ph" className="scroll-mt-24 text-xl font-semibold">{t("pp.clips")}</h2>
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
