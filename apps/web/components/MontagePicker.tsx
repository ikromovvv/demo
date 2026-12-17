"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Check, X } from "lucide-react";
import { getMatch, listMatches, type MatchListDto, type MontageSource } from "@/lib/api";
import { MAX_MONTAGE_ROUNDS } from "@/lib/clipOptions";
import { mapLabel } from "@/lib/data";
import { useI18n } from "@/lib/i18n";
import { montageRounds, moveMontageSource, sourceRoundCount, toggleSourceRound } from "@/lib/montageSources";

export function MontagePicker({ steamid, sources, onChange }: {
  steamid: string;
  sources: MontageSource[];
  onChange: (sources: MontageSource[]) => void;
}) {
  const { t } = useI18n();
  const format = useRegionalFormats();
  const [matches, setMatches] = useState<MatchListDto[]>([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [listState, setListState] = useState<"loading" | "ready" | "error">("loading");
  const [matchId, setMatchId] = useState(0);
  const [rounds, setRounds] = useState<number[]>([]);
  const [roundState, setRoundState] = useState<"loading" | "ready" | "error">("ready");
  const [retry, setRetry] = useState(0);
  const count = sourceRoundCount(sources);
  const selectedRounds = sources.find((source) => source.match_id === matchId)?.rounds ?? [];
  const label = (match: MatchListDto) =>
    `${mapLabel(match.map_name)} · ${format.date(match.played_at ?? match.created_at, { dateStyle: "medium" })} · #${match.id}`;

  useEffect(() => {
    let active = true;
    listMatches(page).then(({ results, next }) => {
      if (!active) return;
      const own = results.filter((match) => match.mine?.steamid === steamid && ["analyzed", "ready"].includes(match.demo.status));
      setMatches((previous) => [...new Map([...previous, ...own].map((match) => [match.id, match])).values()]);
      setHasMore(Boolean(next));
      setListState("ready");
    }).catch(() => { if (active) setListState("error"); });
    return () => { active = false; };
  }, [page, retry, steamid]);

  useEffect(() => {
    if (!matchId) return;
    let active = true;
    getMatch(String(matchId)).then((match) => {
      if (!active) return;
      setRounds(match.players.some((player) => player.steamid === steamid) ? montageRounds(match, steamid) : []);
      setRoundState("ready");
    }).catch(() => { if (active) setRoundState("error"); });
    return () => { active = false; };
  }, [matchId, retry, steamid]);

  return (
    <div className="space-y-4 rounded-xl border border-cyan/30 bg-cyan/5 p-3 sm:p-4">
      <div className="space-y-1">
        <h3 className="font-semibold">{t("mont.multiSources")}</h3>
        <p className="text-sm text-muted">{t("mont.multiHelp")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid w-full min-w-0 gap-1 text-sm sm:w-auto sm:flex-1">
          {t("mont.multiMatch")}
          <select value={matchId || ""} disabled={!matches.length} onChange={(event) => {
            const id = Number(event.target.value);
            setMatchId(id);
            setRounds([]);
            setRoundState(id ? "loading" : "ready");
          }} className="w-full min-w-0 rounded-lg border border-line bg-surface px-2.5 py-2 disabled:opacity-55">
            <option value="">{t("mont.multiChoose")}</option>
            {matches.map((match) => <option key={match.id} value={match.id}>{label(match)}</option>)}
          </select>
        </label>
        {hasMore && listState === "ready" && <button type="button" onClick={() => {
          setListState("loading");
          setPage(page + 1);
        }} className="rounded-lg border border-line bg-elevated px-3 py-2 text-sm">{t("mont.multiMore")}</button>}
      </div>
      {listState === "loading" && <p role="status" className="text-sm text-muted">{t("mont.multiLoading")}</p>}
      {listState === "ready" && !matches.length && <p role="status" className="text-sm text-muted">{t(hasMore ? "mont.multiNonePage" : "mont.multiNone")}</p>}
      {(listState === "error" || roundState === "error") && (
        <div className="flex flex-wrap items-center gap-2">
          <p role="alert" className="text-sm text-error">{t("mont.multiLoadError")}</p>
          <button type="button" onClick={() => {
            if (listState === "error") setListState("loading");
            if (roundState === "error") setRoundState("loading");
            setRetry(retry + 1);
          }} className="rounded-lg border border-line bg-elevated px-3 py-2 text-sm">{t("clip.retry")}</button>
        </div>
      )}
      {matchId > 0 && roundState === "loading" && <p role="status" className="text-sm text-muted">{t("mp.loading")}</p>}
      {matchId > 0 && roundState === "ready" && (
        rounds.length ? <div role="group" aria-label={t("mont.pick")} className="flex flex-wrap gap-1.5">
          {rounds.map((round) => {
            const selected = selectedRounds.includes(round);
            return <button key={round} type="button" aria-pressed={selected} aria-label={`${t("clip.round")} ${round}`}
              disabled={!selected && count >= MAX_MONTAGE_ROUNDS} onClick={() => onChange(toggleSourceRound(sources, matchId, round, MAX_MONTAGE_ROUNDS))}
              className={`inline-flex min-h-11 min-w-11 items-center justify-center gap-1 rounded-lg border px-2 font-mono text-xs disabled:opacity-45 ${selected ? "border-cyan bg-cyan/15 text-cyan" : "border-line bg-surface hover:border-cyan/50"}`}>
              {selected && <Check size={13} aria-hidden="true" />} R{round}
            </button>;
          })}
        </div> : <p role="status" className="text-sm text-muted">{t("mont.multiNoRounds")}</p>
      )}
      <div className="space-y-2 border-t border-line pt-3">
        <p role="status" className="text-sm font-semibold">{t("mont.multiCount", { m: sources.length, n: count })}</p>
        {sources.length > 0 && <ol className="space-y-2">
          {sources.map((source, index) => {
            const match = matches.find((entry) => entry.id === source.match_id);
            const name = match ? label(match) : `#${source.match_id}`;
            return (
              <li key={source.match_id} className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface p-2.5">
                <div className="min-w-28 flex-1">
                  <div className="break-words text-sm font-semibold">{index + 1}. {name}</div>
                  <div className="font-mono text-xs text-muted">{source.rounds.map((round) => `R${round}`).join(", ")}</div>
                </div>
                <div className="flex gap-1">
                  {([
                    { icon: ArrowUp, key: "mont.multiUp", disabled: index === 0, action: () => moveMontageSource(sources, index, -1) },
                    { icon: ArrowDown, key: "mont.multiDown", disabled: index === sources.length - 1, action: () => moveMontageSource(sources, index, 1) },
                    { icon: X, key: "mont.multiRemove", disabled: false, action: () => sources.filter((entry) => entry !== source) },
                  ] as const).map(({ icon: Icon, key, disabled, action }) =>
                    <button key={key} type="button" disabled={disabled} aria-label={`${t(key)} · ${name}`} title={t(key)}
                      onClick={() => onChange(action())} className="grid size-10 place-items-center rounded-lg border border-line hover:border-cyan/50 disabled:opacity-40">
                      <Icon size={16} aria-hidden="true" />
                    </button>)}
                </div>
              </li>
            );
          })}
        </ol>}
      </div>
    </div>
  );
}
