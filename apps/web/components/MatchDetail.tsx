"use client";

import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { getMatch } from "@/lib/api";
import { prettyTeam, sampleMatch, SAMPLE_ME, sides } from "@/lib/data";
import { useT } from "@/lib/i18n";
import type { MatchView } from "@/lib/types";
import { HighlightList, RoundTimeline, SampleNotice, Scoreboard } from "./match";
import { ClipError, ClipsProvider, ClipVersions } from "./clips";
import { ActionCards, BestMoments, MatchHero } from "./matchpage";
import { MatchCoachPanel } from "./CoachPanel";
import { Replay2D } from "./Replay2D";
import { IntegrityBanner } from "./IntegrityBanner";
import { EconomyPanel } from "./EconomyPanel";
import { Replay3DLauncher } from "./Replay3D";

export function MatchDetail({ id }: { id: string }) {
  const [m, setM] = useState<MatchView | null>(id === "sample" ? sampleMatch() : null);
  const [err, setErr] = useState<string | null>(null);
  const t = useT();

  useEffect(() => {
    if (id === "sample") return;
    getMatch(id).then(setM).catch((e: Error) => setErr(e.message));
  }, [id]);

  if (err) return <p role="alert" className="card p-6 text-error">{t("mp.loadErr")} {err}</p>;
  if (!m) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;

  // "me" is only known for the sample or when the user's linked Steam ID is in the match.
  const known = m.players.find((p) => p.is_me)?.steamid ?? (m.isSample ? SAMPLE_ME : null);
  const me = known ?? m.teams[0]?.players[0] ?? m.players[0]?.steamid ?? ""; // reference player for ordering only
  const hasMe = known !== null;
  const { mine, theirs } = sides(m, me);
  const names = Object.fromEntries(m.players.map((p) => [p.steamid, p.name]));
  const minor = m.highlights.filter((h) => !["entry_frag", "round_winner"].includes(h.type));

  return (
    <ClipsProvider matchId={m.id} enabled={!m.isSample}>
    <div className="space-y-6">
      {m.isSample && <SampleNotice />}
      {!m.isSample && hasMe && <IntegrityBanner matchId={m.id} />}
      <MatchHero m={m} me={me} hasMe={hasMe} />
      <ActionCards m={m} me={hasMe ? me : ""} />
      <ClipError />
      <ClipVersions />
      <BestMoments m={m} me={hasMe ? me : ""} />
      {!hasMe && (
        <p className="text-sm text-muted">
          {t("mp.linkSteam")}
        </p>
      )}

      <section aria-labelledby="rounds" className="card p-5">
        <h2 id="rounds" className="mb-3 font-semibold">{t("mp.roundsH")}</h2>
        <RoundTimeline match={m} me={me} />
      </section>

      {!m.isSample && <EconomyPanel matchId={m.id} />}

      {!m.isSample && <Replay3DLauncher matchId={m.id} rounds={m.rounds.map((r) => r.number)} me={hasMe ? me : ""} />}

      {!m.isSample && <Replay2D matchId={m.id} rounds={m.rounds.map((r) => r.number)} me={hasMe ? me : ""} />}

      {!m.isSample && hasMe && <MatchCoachPanel matchId={m.id} />}

      <div className="grid gap-6">
        {[
          { title: `${prettyTeam(mine.name, t)} · ${mine.score}`, list: m.players.filter((p) => mine.players.includes(p.steamid)) },
          { title: `${prettyTeam(theirs.name, t)} · ${theirs.score}`, list: m.players.filter((p) => !mine.players.includes(p.steamid)) },
        ].map((tm) => (
          <section key={tm.title} aria-label={tm.title} className="card min-w-0 p-2 pt-4">
            <h2 className="mb-2 px-3 font-semibold">{tm.title}</h2>
            <Scoreboard players={tm.list.map((p) => ({ ...p, is_me: hasMe && p.steamid === me }))} caption={t("mp.scoreboard", { team: tm.title })} />
          </section>
        ))}
      </div>

      <details className="card p-5">
        <summary className="cursor-pointer font-semibold">{t("mp.events", { n: minor.length })}</summary>
        <p className="mb-2 mt-1 text-xs text-muted">{t("mp.eventsX")}</p>
        <HighlightList items={minor} names={names} tickrate={m.tickrate} />
      </details>

      {m.warnings.length > 0 && (
        <ul className="space-y-1 text-xs text-muted">
          {m.warnings.map((w) => <li key={w} className="flex items-center gap-2"><AlertTriangle size={13} className="text-warning" aria-hidden="true" /> {t("mp.parserNote")} {w}</li>)}
        </ul>
      )}
      <p className="text-xs text-muted">
        {t("mp.footer")}
      </p>
    </div>
    </ClipsProvider>
  );
}
