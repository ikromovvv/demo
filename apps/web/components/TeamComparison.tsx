"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { GitCompareArrows } from "lucide-react";
import { compareTeam, listTeams, type CompareDays, type CompareQuery, type ComparisonSide, type TeamAnalytics, type TeamComparisonResult, type TeamRow } from "@/lib/api";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { useI18n } from "@/lib/i18n";
import { COMPARISON_DAYS, comparisonAccessDenied, comparisonDate, comparisonPlayers, comparisonSelection, comparisonTeams, comparisonValue, validComparison, withDistinctLabels } from "@/lib/team-comparison";

const field = "mt-1 block w-full min-w-0 rounded-lg border border-line bg-surface px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-primary";
const primary = "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50";
const secondary = "rounded-lg border border-line px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-primary";

type Props = {
  teamId: number;
  analytics: TeamAnalytics | null;
  analyticsFailed: boolean;
  retryAnalytics: () => void;
  revalidateAccess: () => void;
  isCurrent: () => boolean;
};

type ResultState = { status: "loading" | "forbidden" | "failed" } | { status: "ready"; data: TeamComparisonResult };
type TeamsState = { status: "loading" | "failed" } | { status: "ready"; results: TeamRow[] };

export function TeamComparison({ teamId, analytics, analyticsFailed, retryAnalytics, revalidateAccess, isCurrent }: Props) {
  const { t } = useI18n();
  const [kind, setKind] = useState<CompareQuery["kind"]>("players");
  const [left, setLeft] = useState(0);
  const [right, setRight] = useState(0);
  const [days, setDays] = useState<CompareDays>(30);
  const [result, setResult] = useState<ResultState | null>(null);
  const [teams, setTeams] = useState<TeamsState>();
  const [attempt, setAttempt] = useState(0);
  const active = useRef<AbortController | null>(null);
  const players = comparisonPlayers(analytics);
  const rivals = teams?.status === "ready" ? comparisonTeams(teams.results, teamId) : [];
  const eligible = kind === "players" ? players.map((player) => player.user_id) : rivals.map((team) => team.id);
  const playerOptions = withDistinctLabels(players, (row) => row.user_id, (row) => row.name);
  const teamOptions = withDistinctLabels(rivals, (row) => row.id, (row) => row.tag ? `${row.name} [${row.tag}]` : row.name);
  const query = comparisonSelection(kind, left, right, days, eligible);

  useEffect(() => {
    if (kind !== "teams" || !isCurrent()) return;
    const controller = new AbortController();
    const available = () => !controller.signal.aborted && isCurrent();
    setTeams({ status: "loading" });
    listTeams(controller.signal)
      .then(({ results }) => { if (available()) setTeams({ status: "ready", results }); })
      .catch(() => { if (available()) setTeams({ status: "failed" }); });
    return () => controller.abort();
  }, [kind, attempt, teamId, isCurrent]);

  useEffect(() => () => active.current?.abort(), [teamId, isCurrent]);

  function reset() {
    active.current?.abort();
    active.current = null;
    setResult(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!query || !isCurrent() || active.current) return;
    const controller = new AbortController();
    active.current = controller;
    const available = () => active.current === controller && !controller.signal.aborted && isCurrent();
    setResult({ status: "loading" });
    try {
      const data = await compareTeam(teamId, query, controller.signal);
      if (available()) setResult(validComparison(data, teamId, query) ? { status: "ready", data } : { status: "failed" });
    } catch (error) {
      if (available()) {
        if (comparisonAccessDenied(error)) {
          setResult({ status: "forbidden" });
          revalidateAccess();
        } else {
          setResult({ status: "failed" });
        }
      }
    } finally {
      if (active.current === controller) active.current = null;
    }
  }

  if (!isCurrent()) return null;
  return (
    <section aria-labelledby="team-comparison-heading" className="card space-y-4 p-5">
      <div>
        <h2 id="team-comparison-heading" className="flex items-center gap-2 text-lg font-bold"><GitCompareArrows size={18} className="shrink-0 text-primary" aria-hidden="true" />{t("cmp.title")}</h2>
        <p className="mt-1 text-sm text-muted">{t("cmp.intro")}</p>
      </div>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="min-w-0 text-sm">{t("cmp.kind")}
            <select className={field} value={kind} onChange={(event) => {
              reset();
              setKind(event.target.value as CompareQuery["kind"]);
              setLeft(0);
              setRight(0);
              setTeams(undefined);
            }}>
              <option value="players">{t("cmp.players")}</option>
              <option value="teams">{t("cmp.teams")}</option>
            </select>
          </label>
          <label className="min-w-0 text-sm">{t("cmp.period")}
            <select className={field} value={days} onChange={(event) => { reset(); setDays(Number(event.target.value) as CompareDays); }}>
              {COMPARISON_DAYS.map((n) => <option key={n} value={n}>{t("cmp.days", { n })}</option>)}
            </select>
          </label>
          {kind === "players" ? <>
            <label className="min-w-0 text-sm">{t("cmp.leftPlayer")}
              <select className={field} value={left} disabled={players.length < 2} onChange={(event) => { reset(); setLeft(Number(event.target.value)); }}>
                <option value={0}>{t("cmp.choose")}</option>
                {playerOptions.filter(({ row }) => row.user_id !== right).map(({ row, label }) => <option key={row.user_id} value={row.user_id}>{label}</option>)}
              </select>
            </label>
            <label className="min-w-0 text-sm">{t("cmp.rightPlayer")}
              <select className={field} value={right} disabled={players.length < 2} onChange={(event) => { reset(); setRight(Number(event.target.value)); }}>
                <option value={0}>{t("cmp.choose")}</option>
                {playerOptions.filter(({ row }) => row.user_id !== left).map(({ row, label }) => <option key={row.user_id} value={row.user_id}>{label}</option>)}
              </select>
            </label>
          </> : (
            <label className="min-w-0 text-sm lg:col-span-2">{t("cmp.rightTeam")}
              <select className={field} value={right} disabled={!rivals.length} onChange={(event) => { reset(); setRight(Number(event.target.value)); }}>
                <option value={0}>{t("cmp.choose")}</option>
                {teamOptions.map(({ row, label }) => <option key={row.id} value={row.id}>{label}</option>)}
              </select>
            </label>
          )}
        </div>
        {kind === "players" && analyticsFailed && (
          <div className="space-y-2"><p role="alert" className="text-sm text-error">{t("cmp.rosterError")}</p><button type="button" className={secondary} onClick={retryAnalytics}>{t("cmp.retry")}</button></div>
        )}
        {kind === "players" && analytics && players.length < 2 && <p className="text-sm text-muted">{t("cmp.noPlayers")}</p>}
        {kind === "players" && !analytics && !analyticsFailed && <p role="status" className="text-sm text-muted">{t("cmp.loading")}</p>}
        {kind === "teams" && (!teams || teams.status === "loading") && <p role="status" className="text-sm text-muted">{t("cmp.loadingTeams")}</p>}
        {kind === "teams" && teams?.status === "failed" && (
          <div className="space-y-2"><p role="alert" className="text-sm text-error">{t("cmp.teamError")}</p><button type="button" className={secondary} onClick={() => setAttempt((n) => n + 1)}>{t("cmp.retry")}</button></div>
        )}
        {kind === "teams" && teams?.status === "ready" && !rivals.length && <p className="text-sm text-muted">{t("cmp.noTeams")}</p>}
        <button disabled={!query || result?.status === "loading"} className={primary}>{t("cmp.run")}</button>
      </form>
      {result?.status === "loading" && <p role="status" className="text-sm text-muted">{t("cmp.loading")}</p>}
      {result?.status === "forbidden" && <p role="alert" className="text-sm text-error">{t("cmp.forbidden")}</p>}
      {result?.status === "failed" && <p role="alert" className="text-sm text-error">{t("cmp.failed")}</p>}
      {query && result?.status === "ready" && validComparison(result.data, teamId, query) && <ComparisonTable data={result.data} />}
    </section>
  );
}

function ComparisonTable({ data }: { data: TeamComparisonResult }) {
  const { t } = useI18n();
  const { locale } = useRegionalFormats();
  const localDate = (value: string) => comparisonDate(value, locale) ?? t("cmp.unavailable");
  const sides = withDistinctLabels([data.left, data.right], (side) => side.id, (side) => side.name);
  const rows: { key: keyof Omit<ComparisonSide, "id" | "name">; label: string; decimals: number; percent?: boolean }[] = [
    { key: "matches", label: t("cmp.games"), decimals: 0 },
    { key: "players", label: t("cmp.contributors"), decimals: 0 },
    { key: "kd", label: "K/D", decimals: 2 },
    { key: "adr", label: "ADR", decimals: 1 },
    { key: "rating", label: t("an.rating"), decimals: 2 },
    { key: "kast_pct", label: "KAST", decimals: 1, percent: true },
    { key: "hs_pct", label: "HS", decimals: 1, percent: true },
  ];
  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full table-fixed text-sm">
          <caption className="px-3 py-2 text-left text-xs text-muted">{t("cmp.window", { start: localDate(data.start), end: localDate(data.end) })}</caption>
          <thead className="border-y border-line bg-elevated/40 text-left">
            <tr>
              <th scope="col" className="w-2/5 break-words px-3 py-2">{t("cmp.metric")}</th>
              {sides.map(({ row, label }) => <th key={row.id} scope="col" className="break-words px-3 py-2">{label}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map(({ key, label, decimals, percent }) => <tr key={key}>
              <th scope="row" className="break-words px-3 py-2 text-left font-medium">{label}</th>
              {[data.left, data.right].map((side) => (
                <td key={side.id} className="px-3 py-2">
                  {comparisonValue(side[key], locale, decimals, percent) ?? <span aria-label={t("cmp.unavailable")} className="text-muted">—</span>}
                </td>
              ))}
            </tr>)}
          </tbody>
        </table>
      </div>
      {sides.filter(({ row }) => !row.matches).map(({ row, label }) => <p className="text-sm text-muted" key={row.id}>{t("cmp.noMatches", { name: label })}</p>)}
      <p className="text-xs text-muted">{t("cmp.counts")} {data.formula === "hltv_1_0" ? t("cmp.formula") : t("cmp.ratingOther", { formula: data.formula })}</p>
    </div>
  );
}
