"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { ArrowUpRight, Check, ChevronLeft, ChevronRight, GitCompareArrows, Search, Shield, Trophy, Users } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { call, getFriends, getPublicProfile, getToken, type Analytics, type FriendsData, type MatchListDto, type PublicProfile } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useI18n, useT } from "@/lib/i18n";
import {
  comparableRatingFormula, compareMatchTeams, comparisonNumber, comparisonTally, defaultMatchPair, faceitCompareError, faceitComparePath, friendLookup, matchPlayers, metricLeader, pairedBarWidths,
  playerTeam, publicCareer, type ComparisonMatch, type ScoredMetric,
} from "@/lib/match-comparison";
import { playerProfilePath } from "@/lib/player-navigation";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { matchDateOptions } from "@/lib/regional";
import type { PlayerStat, TeamInfo } from "@/lib/types";
import { ProviderFriends } from "./ProviderFriends";

type HistoryPage = { results: MatchListDto[]; next?: string | null; previous?: string | null };
type Load<T> = { state: "loading" | "error" | "signin" } | { state: "ready"; data: T };
type Metric = ScoredMetric & { label: string; percent?: boolean };
type FaceitRow = { name: string; matches: number; elo: number | null; level: number | null; kd: number | null;
  adr: number | null; win_rate: number | null; kills: number | null; deaths: number | null; assists: number | null };
type FaceitComparisonResult = { left: FaceitRow; right: FaceitRow | null };
type SteamComparisonResult = { state: "ready" } & FaceitComparisonResult
  | { state: "absent" | "private" | "unlinked" | "not_configured" | "unavailable" };
type FaceitComparisonSource = "nickname" | "friend" | "steam";
type FriendList = FriendsData["friends"] | "loading" | "error";
type OpponentScope = { friends: FriendList; retryFriends: () => void; isCurrent: () => boolean;
  onSteamFriend?: (username: string) => void; onSteamFaceit?: (steamId: string) => void };

const FACEIT_COPY = {
  en: {
    nickname: "FACEIT nickname", sample: "Up to the latest 100 CS2 FACEIT matches per player.",
    level: "Level", kd: "K/D · totals", adr: "ADR · match avg.", kills: "Kills / match", deaths: "Deaths / match", assists: "Assists / match",
    invalid: "Enter a valid FACEIT nickname for another player.", missing: "FACEIT player was not found.",
    unavailable: "FACEIT comparison is unavailable right now.", limited: "Too many requests. Try again shortly.",
    friend: "This friend’s FACEIT nickname is unavailable.", noFriendsFound: "No matching friends.",
    steamAbsent: "No FACEIT CS2 stats were found for this Steam friend.",
    steamPrivate: "Steam’s friends list is private.", steamUnlinked: "Link Steam and FACEIT in Settings to compare this friend.",
  },
  ru: {
    nickname: "Никнейм FACEIT", sample: "До 100 последних матчей CS2 на FACEIT для каждого игрока.",
    level: "Уровень", kd: "K/D · суммарно", adr: "ADR · среднее по матчам", kills: "Убийства / матч", deaths: "Смерти / матч", assists: "Ассисты / матч",
    invalid: "Введите действительный никнейм другого игрока FACEIT.", missing: "Игрок FACEIT не найден.",
    unavailable: "Сравнение FACEIT сейчас недоступно.", limited: "Слишком много запросов. Повторите чуть позже.",
    friend: "Никнейм FACEIT этого друга недоступен.", noFriendsFound: "Подходящих друзей нет.",
    steamAbsent: "Для этого друга из Steam нет статистики FACEIT по CS2.",
    steamPrivate: "Список друзей в Steam скрыт.", steamUnlinked: "Привяжите Steam и FACEIT в настройках, чтобы сравнить статистику.",
  },
  uz: {
    nickname: "FACEIT niki", sample: "Har bir oʻyinchining FACEIT’dagi soʻnggi 100 tagacha CS2 matchi.",
    level: "Daraja", kd: "K/D · jami", adr: "ADR · matchlar boʻyicha oʻrtacha", kills: "Kill / match", deaths: "Oʻlim / match", assists: "Assist / match",
    invalid: "Boshqa FACEIT oʻyinchisining toʻgʻri nikini kiriting.", missing: "FACEIT oʻyinchisi topilmadi.",
    unavailable: "FACEIT taqqoslash hozir mavjud emas.", limited: "Soʻrovlar koʻp. Birozdan soʻng qayta urinib koʻring.",
    friend: "Bu doʻstingizning FACEIT niki mavjud emas.", noFriendsFound: "Mos doʻst topilmadi.",
    steamAbsent: "Bu Steam doʻsti uchun FACEIT CS2 statistikasi topilmadi.",
    steamPrivate: "Steam doʻstlari roʻyxati yopiq.", steamUnlinked: "Doʻstni taqqoslash uchun Steam va FACEIT hisoblarini sozlamalarda ulang.",
  },
} as const;

const field = "mt-1.5 block min-h-11 w-full min-w-0 rounded-xl border border-line bg-bg/80 px-3 py-2 text-sm font-medium text-ink hover:border-primary/60";
const smallButton = "inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl border border-line bg-bg/70 px-3 py-2 text-xs font-semibold text-ink hover:border-primary/60 disabled:opacity-40";

function teamName(team: TeamInfo) {
  return team.name?.trim() || team.start_side || "—";
}

function useVerdictCopy() {
  const { lang } = useI18n();
  if (lang === "uz") return {
    tie: "Natija teng", empty: "Xulosa uchun maʼlumot yetarli emas", leads: "Ustun", heading: "Koʻrsatkichlar boʻyicha ustun",
    wins: "Ustun ko‘rsatkichlar", ties: "Teng",
  };
  if (lang === "ru") return {
    tie: "Равный результат", empty: "Недостаточно данных для вывода", leads: "Преимущество", heading: "Лидер по показателям",
    wins: "Лучшие показатели", ties: "Равных",
  };
  return {
    tie: "Even result", empty: "Not enough data to compare", leads: "Leads", heading: "Overall leader",
    wins: "Metrics led", ties: "Tied",
  };
}

function ComparisonVerdict({ left, right, metrics }: { left: string; right: string; metrics: Metric[] }) {
  const copy = useVerdictCopy();
  const { number } = useRegionalFormats();
  const score = comparisonTally(metrics);
  const total = score.left + score.right + score.tie;
  const winner = score.left === score.right ? null : score.left > score.right ? left : right;
  return <div role="status" className="flex min-w-0 items-start gap-3 rounded-xl border border-primary/25 bg-primary/[0.07] px-4 py-3">
    <Trophy size={19} className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
    <div className="min-w-0">
      <p className="break-words text-sm font-semibold text-ink">{winner ? `${copy.heading} · ${winner}` : total ? copy.tie : copy.empty}</p>
      {total > 0 && <p className="mt-1 break-words text-xs text-muted">
        {copy.wins} · {left} {number(score.left)}/{number(total)} · {right} {number(score.right)}/{number(total)}
        {score.tie > 0 && ` · ${copy.ties} ${number(score.tie)}`}
      </p>}
    </div>
  </div>;
}

function ComparisonMetrics({ left, right, metrics }: { left: string; right: string; metrics: Metric[] }) {
  const t = useT();
  const copy = useVerdictCopy();
  const { number } = useRegionalFormats();
  const value = (raw: number | null, digits = 0, percent = false) => {
    const n = comparisonNumber(raw);
    return n === null ? "—" : number(percent ? n / 100 : n, {
      style: percent ? "percent" : "decimal", minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
  };
  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-surface/75">
      <table className="w-full table-fixed border-collapse text-sm">
        <thead className="border-b border-line bg-bg/45">
          <tr>
            <th scope="col" className="break-words px-3 py-3 text-left text-xs font-semibold text-primary sm:px-5 sm:text-sm">{left}</th>
            <th scope="col" className="px-1 py-3 text-center text-xs font-medium text-muted">{t("cmp.metric")}</th>
            <th scope="col" className="break-words px-3 py-3 text-right text-xs font-semibold text-ink sm:px-5 sm:text-sm">{right}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line/75">
          {metrics.map((metric) => {
            const { label, left: a, right: b, digits, percent, comparable = true } = metric;
            const widths = comparable ? pairedBarWidths(a, b) : null;
            const leader = metricLeader(metric);
            return (
              <tr key={label} className="hover:bg-primary/5">
                <td className="px-3 py-3 text-left sm:px-5">
                  <span className="inline-flex items-center gap-1 font-mono text-sm font-semibold tabular-nums text-ink sm:text-base">
                    {value(a, digits, percent)}
                    {leader === "left" && <><Check size={14} className="text-primary" aria-hidden="true" /><span className="sr-only">{copy.leads}</span></>}
                  </span>
                  <div aria-hidden="true" className="mt-1.5 flex h-1.5 justify-end overflow-hidden rounded-full bg-line/80">
                    {widths && <span className="rounded-full bg-primary" style={{ width: `${widths[0]}%` }} />}
                  </div>
                </td>
                <th scope="row" className="break-words px-1 py-3 text-center text-xs font-medium text-muted sm:text-sm">{label}</th>
                <td className="px-3 py-3 text-right sm:px-5">
                  <span className="inline-flex items-center gap-1 font-mono text-sm font-semibold tabular-nums text-ink sm:text-base">
                    {leader === "right" && <><Check size={14} className="text-primary" aria-hidden="true" /><span className="sr-only">{copy.leads}</span></>}
                    {value(b, digits, percent)}
                  </span>
                  <div aria-hidden="true" className="mt-1.5 flex h-1.5 overflow-hidden rounded-full bg-line/80">
                    {widths && <span className="rounded-full bg-ink/55" style={{ width: `${widths[1]}%` }} />}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SelectionHeader({ left, right }: {
  left: { name: string; detail?: string };
  right: { name: string; detail?: string };
}) {
  const t = useT();
  return (
    <div className="relative isolate grid min-w-0 grid-cols-2 overflow-hidden rounded-2xl border border-line text-center">
      <div className="min-w-0 border-t-2 border-primary bg-surface py-5 pr-5 pl-3 sm:p-7">
        <p className="break-words text-base font-bold text-ink sm:text-2xl">{left.name}</p>
        {left.detail && <p className="mt-1 break-words text-xs text-muted">{left.detail}</p>}
      </div>
      <span className="absolute top-1/2 left-1/2 -translate-1/2 rounded-lg border border-line bg-bg px-2 py-1 font-mono text-[10px] font-medium text-muted">
        {t("mp.vs")}
      </span>
      <div className="min-w-0 border-t-2 border-line bg-bg py-5 pr-3 pl-5 sm:p-7">
        <p className="break-words text-base font-bold text-ink sm:text-2xl">{right.name}</p>
        {right.detail && <p className="mt-1 break-words text-xs text-muted">{right.detail}</p>}
      </div>
    </div>
  );
}

function OpponentPicker({ faceit = false, friends, retryFriends, isCurrent, onFriend, onManual, onSteamFriend, onSteamFaceit }: OpponentScope & {
  faceit?: boolean;
  onFriend: (username: string) => void;
  onManual: (value: string) => void;
}) {
  const { lang, t } = useI18n();
  const copy = lang === "uz" || lang === "ru" ? FACEIT_COPY[lang] : FACEIT_COPY.en;
  const titleId = useId();
  const [query, setQuery] = useState("");
  const [manual, setManual] = useState("");
  if (!isCurrent()) return null;
  const available = Array.isArray(friends) ? friends : [];
  const term = query.trim().toLowerCase();
  const filtered = available.filter((friend) =>
    friend.username.toLowerCase().includes(term) || (friend.name || "").toLowerCase().includes(term));
  const direct = faceit ? manual.trim() : friendLookup(manual, available);
  const canSubmit = Boolean(direct && (faceit || playerProfilePath(direct)));
  return (
    <section aria-labelledby={titleId} className="min-w-0 rounded-2xl border border-line bg-surface/75">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3 sm:px-5">
        <h3 id={titleId} className="flex items-center gap-2 text-base font-semibold">
          <Users size={18} className="text-primary" aria-hidden="true" /> {t("fr.list")} · DemoLens
        </h3>
        {available.length > 0 && <Link href="/friends" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
          {t("nav.friends")} <ArrowUpRight size={14} aria-hidden="true" />
        </Link>}
      </div>
      <div className="space-y-3 px-4 py-4 sm:px-5">
        {available.length > 0 && <label className="relative block">
          <span className="sr-only">{t("land.search")} · {t("nav.friends")}</span>
          <Search size={17} className="pointer-events-none absolute top-3.5 left-3 text-muted" aria-hidden="true" />
          <input type="search" className={`${field} mt-0 pl-10`} value={query}
            onChange={(event) => setQuery(event.target.value)} placeholder={t("land.search")} autoComplete="off" />
        </label>}
        {friends === "loading" && <p role="status" className="p-2 text-sm text-muted">{t("fr.loading")}</p>}
        {friends === "error" && <div role="alert" className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted">
          <p>{t("fr.loadFailed")}</p>
          <button type="button" className={smallButton} onClick={retryFriends}>{t("cmp.retry")}</button>
        </div>}
        {Array.isArray(friends) && filtered.length === 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 p-2 text-sm text-muted">
            <p role="status">{friends.length ? copy.noFriendsFound : t("fr.none")}</p>
            {friends.length === 0 && <Link href="/friends" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
              {t("nav.friends")} <ArrowUpRight size={14} aria-hidden="true" />
            </Link>}
          </div>
        )}
        {filtered.length > 0 && (
          <ul className="grid max-h-56 grid-cols-1 gap-2 overflow-y-auto p-0.5 sm:grid-cols-2">
            {filtered.map((friend) => (
              <li key={friend.user_id}>
                <button type="button" onClick={() => { if (isCurrent()) onFriend(friend.username); }}
                  className="flex min-h-12 w-full items-center gap-3 rounded-lg border border-line bg-bg px-3 py-2 text-left hover:border-primary/60 hover:bg-primary/8">
                  <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-lg bg-elevated text-xs font-bold uppercase text-primary">
                    {Array.from(friend.name || friend.username).slice(0, 2).join("")}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold text-ink">{friend.name || friend.username}</span>
                    {friend.name && friend.name !== friend.username && <span className="block truncate text-xs text-muted">@{friend.username}</span>}
                  </span>
                  <span className="shrink-0 text-xs font-semibold text-primary">{t("cmp.run")}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="grid grid-cols-1 gap-2 border-t border-line px-4 py-3 sm:grid-cols-2 sm:px-5">
        <ProviderFriends provider="steam" isCurrent={isCurrent} onCompare={onSteamFriend ?? (!faceit ? onManual : undefined)}
          onFaceitCompare={onSteamFaceit} linkFaceit={!onSteamFaceit} />
        <ProviderFriends provider="faceit" isCurrent={isCurrent} onCompare={faceit ? onManual : undefined} />
      </div>
      <form className="flex flex-wrap items-end gap-2.5 border-t border-line bg-bg/50 px-4 py-4 sm:px-5" onSubmit={(event) => {
        event.preventDefault();
        if (isCurrent() && canSubmit && direct) onManual(direct);
      }}>
        <label className="min-w-0 grow basis-40 text-xs font-medium text-muted">
          {faceit ? copy.nickname : t("fr.username")}
          <input type="search" value={manual} onChange={(event) => setManual(event.target.value)}
            className={field} maxLength={faceit ? 50 : 150} autoComplete="off" />
        </label>
        <button type="submit" disabled={!canSubmit} className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-primary/50 bg-primary/12 px-3 text-sm font-semibold text-primary disabled:opacity-50">
          <Search size={16} aria-hidden="true" /> {t("land.search")}
        </button>
      </form>
    </section>
  );
}

function MatchComparison({ match }: { match: ComparisonMatch }) {
  const t = useT();
  const players = matchPlayers(match.players);
  const teamStats = compareMatchTeams(match.teams, players);
  const initial = defaultMatchPair(match, players);
  const [pair, setPair] = useState(initial);
  const [mode, setMode] = useState<"players" | "teams">(initial ? "players" : "teams");
  const me = (player: PlayerStat) => player.is_me || player.steamid === match.mine?.steamid;
  const playerName = (player: PlayerStat) => player.name?.trim() || t("lb.player");
  const teamDetail = (player: PlayerStat) => {
    const team = playerTeam(match.teams, player.steamid);
    return [team && teamName(team), me(player) && t("common.you")].filter(Boolean).join(" · ");
  };
  const optionLabel = (player: PlayerStat, index: number) =>
    [playerName(player), teamDetail(player), players.some((other) => other !== player && playerName(other) === playerName(player)) && `#${index + 1}`]
      .filter(Boolean).join(" · ");
  const [left, right] = pair ? pair.map((id) => players.find((player) => player.steamid === id)) : [];
  const canComparePlayers = Boolean(left && right);

  if (!canComparePlayers && !teamStats) return <p className="card p-5 text-sm text-muted">{t("cmp.unavailable")}</p>;

  const formula = left && right ? comparableRatingFormula(left, right, match.rating_formula) : null;
  const playerMetrics: Metric[] = left && right ? [
    { label: t("an.rating"), left: formula ? left.rating : null, right: formula ? right.rating : null, digits: 2 },
    { label: "K/D", left: left.kd, right: right.kd, digits: 2 },
    { label: "ADR", left: left.adr, right: right.adr, digits: 1 },
    { label: "KAST", left: left.kast_pct, right: right.kast_pct, digits: 1, percent: true },
    { label: "HS %", left: left.hs_pct, right: right.hs_pct, digits: 1, percent: true },
    { label: t("an.entry"), left: left.entry_success_pct, right: right.entry_success_pct, digits: 1, percent: true },
    { label: "K", left: left.kills, right: right.kills },
    { label: "D", left: left.deaths, right: right.deaths },
    { label: "A", left: left.assists, right: right.assists },
  ] : [];

  return (
    <section className="min-w-0 space-y-4" aria-label={t("cmp.title")}>
      <div className="rounded-2xl border border-line bg-surface/80 p-4 sm:p-5">
        <div role="group" aria-label={t("cmp.kind")} className="grid grid-cols-2 gap-1 rounded-xl border border-line bg-bg/65 p-1 sm:inline-grid">
          {([
            ["players", t("cmp.players"), Users, canComparePlayers],
            ["teams", t("cmp.teams"), Shield, Boolean(teamStats)],
          ] as const).map(([id, label, Icon, enabled]) => (
            <button key={id} type="button" aria-pressed={mode === id} disabled={!enabled} onClick={() => setMode(id)}
              className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-3 text-sm font-medium disabled:opacity-40 ${mode === id ? "bg-primary/15 text-primary ring-1 ring-primary/45" : "text-muted hover:text-ink"}`}>
              <Icon size={16} aria-hidden="true" />
              {label}
            </button>
          ))}
        </div>
        {mode === "players" && pair && (
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {([t("cmp.leftPlayer"), t("cmp.rightPlayer")] as const).map((label, index) => (
              <label key={label} className="min-w-0 text-xs font-medium text-muted">
                {label}
                <select value={pair[index]} className={field} onChange={(event) => {
                  const id = event.target.value;
                  if (!players.some((player) => player.steamid === id) || id === pair[1 - index]) return;
                  setPair(index === 0 ? [id, pair[1]] : [pair[0], id]);
                }}>
                  {players.map((player, position) => <option key={player.steamid} value={player.steamid} disabled={player.steamid === pair[1 - index]}>
                    {optionLabel(player, position)}
                  </option>)}
                </select>
              </label>
            ))}
          </div>
        )}
      </div>

      {mode === "players" && left && right && <>
        <SelectionHeader left={{ name: playerName(left), detail: teamDetail(left) }} right={{ name: playerName(right), detail: teamDetail(right) }} />
        <ComparisonMetrics left={playerName(left)} right={playerName(right)} metrics={playerMetrics} />
        {formula && <p className="text-xs text-muted">{t("cmp.ratingOther", { formula })}</p>}
      </>}
      {mode === "teams" && teamStats && (() => {
        const [first, second] = teamStats;
        const metrics: Metric[] = [
          { label: t("ml.colScore"), left: first.rounds, right: second.rounds },
          { label: t("cmp.players"), left: first.players, right: second.players },
          { label: "K", left: first.kills, right: second.kills },
          { label: "D", left: first.deaths, right: second.deaths },
          { label: "A", left: first.assists, right: second.assists },
        ];
        return <>
          <SelectionHeader left={{ name: teamName(first.team) }} right={{ name: teamName(second.team) }} />
          <ComparisonMetrics left={teamName(first.team)} right={teamName(second.team)} metrics={metrics} />
        </>;
      })()}
    </section>
  );
}

function CompareWorkspace() {
  const t = useT();
  const format = useRegionalFormats();
  const [page, setPage] = useState(1);
  const [history, setHistory] = useState<Load<HistoryPage>>({ state: "loading" });
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<Load<ComparisonMatch>>({ state: "loading" });
  const [historyAttempt, retryHistory] = useState(0);
  const [detailAttempt, retryDetail] = useState(0);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setHistory({ state: "signin" });
      return;
    }
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && token === getToken();
    call<HistoryPage>(page === 1 ? "/matches" : `/matches?page=${page}`, { signal: controller.signal, cache: "no-store" })
      .then((data) => {
        if (current()) {
          setHistory({ state: "ready", data });
          setSelected(data.results[0]?.id ?? null);
        }
      })
      .catch((error: { status?: number }) => {
        if (current()) setHistory({ state: error?.status === 401 ? "signin" : "error" });
      });
    return () => controller.abort();
  }, [page, historyAttempt]);

  useEffect(() => {
    if (selected === null) return;
    const token = getToken();
    if (!token) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && token === getToken();
    call<ComparisonMatch>(`/matches/${selected}`, { signal: controller.signal, cache: "no-store" })
      .then((data) => {
        if (current()) setDetail(data.id === selected ? { state: "ready", data } : { state: "error" });
      })
      .catch((error: { status?: number }) => {
        if (current()) setDetail({ state: error?.status === 401 ? "signin" : "error" });
      });
    return () => controller.abort();
  }, [selected, detailAttempt]);

  function openPage(next: number) {
    setHistory({ state: "loading" });
    setDetail({ state: "loading" });
    setSelected(null);
    setPage(next);
  }

  if (history.state === "signin" || detail.state === "signin") return <div className="card space-y-3 p-5">
    <p className="text-sm text-muted">{t("an.signin")}</p>
    <Link href="/login?next=/compare" className="inline-block text-sm font-semibold text-primary underline">{t("dash.signIn")}</Link>
  </div>;
  if (history.state === "loading") return <p role="status" className="card p-5 text-sm text-muted">{t("cmp.loading")}</p>;
  if (history.state === "error") return <div role="alert" className="card space-y-3 p-5">
    <p className="text-sm text-muted">{t("cmp.failed")}</p>
    <button type="button" className={smallButton} onClick={() => { setHistory({ state: "loading" }); retryHistory((n) => n + 1); }}>{t("cmp.retry")}</button>
  </div>;
  if (history.state !== "ready") return null;
  if (!history.data.results.length && page === 1) return <div className="card space-y-3 p-5">
    <p className="text-sm text-muted">{t("ml.empty")}</p>
    <Link href="/matches" className="inline-flex items-center gap-2 text-sm font-semibold text-primary hover:underline">
      {t("dash.upload")} <ArrowUpRight size={15} aria-hidden="true" />
    </Link>
  </div>;

  const description = (match: MatchListDto) => [
    mapLabel(match.map_name) || "—",
    match.played_at && format.date(match.played_at, matchDateOptions(format.locale)),
    `#${match.id}`,
  ].filter(Boolean).join(" · ");
  const match = history.data.results.find((item) => item.id === selected);
  return (
    <div className="min-w-0 space-y-4">
      <div className="flex min-w-0 flex-col gap-3 rounded-2xl border border-line bg-surface/80 p-4 sm:flex-row sm:items-end sm:p-5">
        <label className="min-w-0 flex-1 text-xs font-medium text-muted">
          {t("ml.yours")}
          <select className={field} value={selected ?? ""} disabled={!history.data.results.length} onChange={(event) => {
            const id = Number(event.target.value);
            if (id === selected || !history.data.results.some((item) => item.id === id)) return;
            setDetail({ state: "loading" });
            setSelected(id);
          }}>
            {!history.data.results.length && <option value="">{t("ml.empty")}</option>}
            {history.data.results.map((item) => <option key={item.id} value={item.id}>{description(item)}</option>)}
          </select>
        </label>
        {(page > 1 || history.data.next) && (
          <div role="group" aria-label={t("ml.yours")} className="flex items-center gap-2">
            <button type="button" className={smallButton} disabled={page === 1} onClick={() => openPage(page - 1)}>
              <ChevronLeft size={15} aria-hidden="true" /> {t("lb.prev")}
            </button>
            <button type="button" className={smallButton} disabled={!history.data.next} onClick={() => openPage(page + 1)}>
              {t("lb.next")} <ChevronRight size={15} aria-hidden="true" />
            </button>
          </div>
        )}
      </div>
      {match && (
        <div className="flex flex-wrap items-baseline justify-between gap-2 px-1 text-sm">
          <p className="text-muted">{t("ml.rounds", { n: format.number(match.rounds_played) })}</p>
          <Link href={`/matches/${match.id}`} className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
            {t("hl.open")} <ArrowUpRight size={14} aria-hidden="true" />
          </Link>
        </div>
      )}
      {match && detail.state === "loading" && <p role="status" className="card p-5 text-sm text-muted">{t("cmp.loading")}</p>}
      {detail.state === "error" && <div role="alert" className="card space-y-3 p-5">
        <p className="text-sm text-muted">{t("cmp.failed")}</p>
        <button type="button" className={smallButton} onClick={() => { setDetail({ state: "loading" }); retryDetail((n) => n + 1); }}>{t("cmp.retry")}</button>
      </div>}
      {match && detail.state === "ready" && detail.data.id === selected && <MatchComparison key={detail.data.id} match={detail.data} />}
    </div>
  );
}

function CareerComparison({ steamTarget, ...scope }: OpponentScope & { steamTarget?: { username: string } }) {
  const t = useT();
  const { profile: viewer } = useAccount();
  const { number } = useRegionalFormats();
  const [mine, setMine] = useState<Analytics | "loading" | "error" | "signin">("loading");
  const [peer, setPeer] = useState<PublicProfile | "loading" | "missing" | "error" | null>(null);
  const [attempt, setAttempt] = useState(0);
  const lookup = useRef<AbortController | null>(null);
  const { isCurrent } = scope;

  useEffect(() => {
    if (!isCurrent()) { setMine("signin"); return; }
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && isCurrent();
    call<Analytics>("/analytics", { signal: controller.signal, cache: "no-store" }).then((result) => {
      if (current()) setMine(result);
    }).catch((error: { status?: number }) => {
      if (current()) setMine(error?.status === 401 ? "signin" : "error");
    });
    return () => controller.abort();
  }, [attempt, isCurrent]);
  useEffect(() => () => lookup.current?.abort(), []);

  const choose = useCallback((username: string) => {
    if (!isCurrent() || !username || !playerProfilePath(username)) return;
    lookup.current?.abort();
    const controller = new AbortController();
    lookup.current = controller;
    const current = () => !controller.signal.aborted && isCurrent();
    setPeer("loading");
    getPublicProfile(username, controller.signal).then((profile) => {
      if (current()) setPeer(profile?.sections ? profile : "error");
    }).catch((error: { status?: number }) => {
      if (current()) setPeer(error?.status === 404 ? "missing" : "error");
    });
  }, [isCurrent]);
  useEffect(() => { if (steamTarget) choose(steamTarget.username); }, [choose, steamTarget]);
  if (mine === "signin") return <div className="card space-y-3 p-5">
    <p className="text-sm text-muted">{t("an.signin")}</p>
    <Link href="/login?next=/compare" className="text-sm font-semibold text-primary underline">{t("dash.signIn")}</Link>
  </div>;
  const account = typeof mine === "object" && mine.available ? mine : null;
  const other = peer && typeof peer === "object" ? peer : null;
  const first = account?.career ?? null, second = publicCareer(other);
  const name = viewer?.faceit_nickname || viewer?.username || t("common.you");
  const otherName = other?.faceit_nickname || other?.username || t("cmp.rightPlayer");
  const matchingRating = Boolean(account?.rating_formula && account.rating_formula === other?.rating_formula);
  const leftFormula = account?.rating_formula, rightFormula = second ? other?.rating_formula : undefined;
  const metrics: Metric[] = [
    { label: t("an.matches"), left: first?.matches ?? null, right: second?.matches ?? null },
    { label: t("an.rating"), left: first?.rating ?? null, right: second?.rating ?? null, digits: 2, comparable: matchingRating, direction: "higher" },
    { label: "K/D", left: first?.kd ?? null, right: second?.kd ?? null, digits: 2, direction: "higher" },
    { label: "ADR", left: first?.adr ?? null, right: second?.adr ?? null, digits: 1, direction: "higher" },
    { label: "KAST", left: first?.kast_pct ?? null, right: second?.kast_pct ?? null, digits: 1, percent: true, direction: "higher" },
    { label: "HS %", left: first?.hs_pct ?? null, right: second?.hs_pct ?? null, digits: 1, percent: true, direction: "higher" },
    { label: t("an.entry"), left: first?.entry_success_pct ?? null, right: second?.entry_success_pct ?? null, digits: 1, percent: true, direction: "higher" },
    { label: t("an.util"), left: first?.utility_damage_per_round ?? null, right: second?.utility_damage_per_round ?? null, digits: 1, direction: "higher" },
  ];
  const otherProfile = other && playerProfilePath(other.username);
  return (
    <section aria-label={t("cmp.players")} className="space-y-4">
      <SelectionHeader
        left={{ name, detail: first ? t("an.lead", { n: number(first.matches) }) : t("common.you") }}
        right={{ name: otherName, detail: second ? t("an.lead", { n: number(second.matches) }) : undefined }} />
      {first && second && <ComparisonVerdict left={name} right={otherName} metrics={metrics} />}
      <OpponentPicker {...scope} onFriend={choose} onManual={choose} />
      {mine === "loading" && <p role="status" className="text-sm text-muted">{t("mp.loading")}</p>}
      {mine === "error" && <div role="alert" className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <p>{t("cmp.failed")}</p>
        <button type="button" className={smallButton} onClick={() => { setMine("loading"); setAttempt((n) => n + 1); }}>{t("cmp.retry")}</button>
      </div>}
      {typeof mine === "object" && !mine.available && <p className="text-sm text-muted">{t("dash.empty")}</p>}
      {peer === "loading" && <p role="status" className="text-sm text-muted">{t("cmp.loading")}</p>}
      {peer === "missing" && <p role="status" className="text-sm text-muted">{t("pp.private")}</p>}
      {peer === "error" && <p role="alert" className="text-sm text-error">{t("pp.error")}</p>}
      {other && !second && <p className="text-sm text-muted">{t(other.sections.stats ? "cmp.unavailable" : "pp.statsOff")}</p>}
      {(first || second) && <ComparisonMetrics left={name} right={otherName} metrics={metrics} />}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        {leftFormula && <p>{t("cmp.ratingOther", { formula: matchingRating || !rightFormula ? leftFormula : `${name} · ${leftFormula} / ${otherName} · ${rightFormula}` })}</p>}
        {otherProfile && <Link href={otherProfile} className="inline-flex items-center gap-1.5 font-semibold text-primary hover:underline">
          {t("fr.view")} <ArrowUpRight size={14} aria-hidden="true" />
        </Link>}
      </div>
    </section>
  );
}

function MatchMode() {
  const t = useT();
  const [visited, setVisited] = useState(false);
  return (
    <details className="rounded-2xl border border-line bg-surface/70 p-4 sm:p-5"
      onToggle={(event) => { if (event.currentTarget.open) setVisited(true); }}>
      <summary className="cursor-pointer font-semibold">{t("pp.recent")} · {t("cmp.kind")}</summary>
      {visited && <div className="mt-4"><CompareWorkspace /></div>}
    </details>
  );
}

function FaceitComparison({ fallbackName, steamTarget, ...scope }: OpponentScope & { fallbackName: string; steamTarget?: { steamId: string } }) {
  const { lang, t } = useI18n();
  const copy = lang === "uz" || lang === "ru" ? FACEIT_COPY[lang] : FACEIT_COPY.en;
  const { number } = useRegionalFormats();
  const [result, setResult] = useState<FaceitComparisonResult | null>(null);
  const [pending, setPending] = useState(true);
  const [error, setError] = useState<"invalid" | "missing" | "limited" | "unavailable" | "friend" | "steamAbsent" | "steamPrivate" | "steamUnlinked" | null>(null);
  const request = useRef<AbortController | null>(null);
  const initialSteamTarget = useRef(steamTarget);
  const lastSelection = useRef<{ value: string; source: FaceitComparisonSource }>({ value: "", source: "nickname" });
  const { isCurrent } = scope;
  const load = useCallback(async (value: string, source: FaceitComparisonSource = "nickname") => {
    const token = getToken();
    if (!token || !isCurrent()) return;
    lastSelection.current = { value, source };
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const current = () => !controller.signal.aborted && isCurrent();
    const options = { signal: controller.signal, cache: "no-store" as const, headers: { Authorization: `Token ${token}` } };
    setPending(true);
    setError(null);
    setResult((previous) => previous ? { ...previous, right: null } : null);
    let resolvingFriend = source === "friend";
    try {
      if (source === "steam") {
        const results = await call<SteamComparisonResult>("/auth/friends/providers/steam/faceit", {
          ...options, method: "POST", headers: { ...options.headers, "Content-Type": "application/json" },
          body: JSON.stringify({ steam_id: value }),
        });
        if (!current()) return;
        if (results?.state === "ready" && results.left && results.right) setResult(results);
        else if (results?.state === "absent") setError("steamAbsent");
        else if (results?.state === "private") setError("steamPrivate");
        else if (results?.state === "unlinked") setError("steamUnlinked");
        else setError("unavailable");
        return;
      }
      let nickname = value;
      if (resolvingFriend) {
        const profile = await getPublicProfile(value, controller.signal);
        if (!current()) return;
        nickname = profile?.faceit_nickname?.trim() ?? "";
        if (!nickname) { setError("friend"); return; }
        resolvingFriend = false;
      }
      const results = await call<FaceitComparisonResult>(faceitComparePath(nickname), options);
      if (!current()) return;
      if (results?.left) setResult(results);
      else setError("unavailable");
    } catch (failure) {
      if (!current()) return;
      const status = (failure as { status?: number } | null)?.status;
      setError(resolvingFriend && (status === 403 || status === 404) ? "friend" : faceitCompareError(status));
    } finally {
      if (current()) setPending(false);
    }
  }, [isCurrent]);
  useEffect(() => {
    if (!initialSteamTarget.current) void load("");
    return () => request.current?.abort();
  }, [load]);
  useEffect(() => { if (steamTarget) void load(steamTarget.steamId, "steam"); }, [load, steamTarget]);
  const left = result?.left, right = result?.right;
  const leftName = left?.name || fallbackName || t("common.you"), rightName = right?.name || t("cmp.rightPlayer");
  const metrics: Metric[] = [
    { label: t("an.matches"), left: left?.matches ?? null, right: right?.matches ?? null },
    { label: "ELO", left: left?.elo ?? null, right: right?.elo ?? null, direction: "higher" },
    { label: copy.level, left: left?.level ?? null, right: right?.level ?? null },
    { label: copy.kd, left: left?.kd ?? null, right: right?.kd ?? null, digits: 2, direction: "higher" },
    { label: copy.adr, left: left?.adr ?? null, right: right?.adr ?? null, digits: 1, direction: "higher" },
    { label: t("an.winrate"), left: left?.win_rate ?? null, right: right?.win_rate ?? null, digits: 1, percent: true, direction: "higher" },
    { label: copy.kills, left: left?.kills ?? null, right: right?.kills ?? null, digits: 1, direction: "higher" },
    { label: copy.deaths, left: left?.deaths ?? null, right: right?.deaths ?? null, digits: 1, direction: "lower" },
    { label: copy.assists, left: left?.assists ?? null, right: right?.assists ?? null, digits: 1, direction: "higher" },
  ];
  return (
    <section className="space-y-4" aria-label="FACEIT">
      <SelectionHeader left={{ name: leftName, detail: left ? t("ml.nGames", { n: number(left.matches) }) : t("common.you") }}
        right={{ name: rightName, detail: right ? t("ml.nGames", { n: number(right.matches) }) : undefined }} />
      {!pending && !error && left && right && <ComparisonVerdict left={leftName} right={rightName} metrics={metrics} />}
      <OpponentPicker {...scope} faceit onFriend={(name) => void load(name, "friend")} onManual={(name) => void load(name)}
        onSteamFaceit={(steamId) => void load(steamId, "steam")} />
      <p className="text-xs text-muted">{copy.sample}</p>
      {pending && <p role="status" className="text-sm text-muted">{t("cmp.loading")}</p>}
      {error && <p role="alert" className="text-sm text-error">{copy[error]}</p>}
      {(error === "unavailable" || error === "limited") && <button type="button" className={smallButton}
        onClick={() => void load(lastSelection.current.value, lastSelection.current.source)}>{t("cmp.retry")}</button>}
      {left && <ComparisonMetrics left={leftName} right={rightName} metrics={metrics} />}
    </section>
  );
}

function ComparisonTabs({ linked, nickname, accountReady }: { linked: boolean; nickname: string; accountReady: boolean }) {
  const t = useT();
  const [mode, setMode] = useState<"faceit" | "career" | null>(null);
  const [visited, setVisited] = useState({ faceit: false, career: false });
  const [sessionToken, setSessionToken] = useState<string | null>();
  const [friends, setFriends] = useState<FriendList>("loading");
  const [steamTarget, setSteamTarget] = useState<{ username: string }>();
  const [faceitSteamTarget, setFaceitSteamTarget] = useState<{ steamId: string }>();
  const [friendsAttempt, reloadFriends] = useState(0);
  const isCurrent = useCallback(() => Boolean(sessionToken) && getToken() === sessionToken, [sessionToken]);
  useEffect(() => { setSessionToken(getToken()); }, []);
  useEffect(() => {
    if (!isCurrent()) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && isCurrent();
    getFriends(controller.signal).then((result) => {
      if (current()) setFriends(Array.isArray(result?.friends) ? result.friends : "error");
    }).catch(() => { if (current()) setFriends("error"); });
    return () => controller.abort();
  }, [friendsAttempt, isCurrent]);
  const scope = { friends, isCurrent, retryFriends: () => {
    if (!isCurrent()) return;
    setFriends("loading");
    reloadFriends((n) => n + 1);
  } };
  const awaitingAccount = sessionToken === undefined || Boolean(sessionToken && !isCurrent())
    || mode === null && !accountReady && sessionToken !== null;
  const active = linked && (mode ?? "faceit") === "faceit" ? "faceit" : "career";
  function select(next: "faceit" | "career") {
    if (!awaitingAccount) setVisited((pages) => ({ ...pages, [active]: true }));
    setMode(next);
  }
  return <>
    <div role="group" aria-label={t("cmp.kind")} className="flex w-fit gap-1 rounded-xl border border-line bg-surface/75 p-1">
      {linked && <button type="button" aria-pressed={active === "faceit"} onClick={() => select("faceit")}
        className="min-h-10 rounded-lg px-4 text-sm font-semibold text-muted aria-pressed:bg-primary/20 aria-pressed:text-ink">
        FACEIT
      </button>}
      <button type="button" aria-pressed={!awaitingAccount && active === "career"} onClick={() => select("career")}
        className="min-h-10 rounded-lg px-4 text-sm font-semibold text-muted aria-pressed:bg-primary/20 aria-pressed:text-ink">
        {t("an.career")}
      </button>
    </div>
    {awaitingAccount && <p role="status" className="card p-5 text-sm text-muted">{t("cmp.loading")}</p>}
    {!awaitingAccount && linked && (active === "faceit" || visited.faceit) && (
      <div hidden={active !== "faceit"}><FaceitComparison {...scope} fallbackName={nickname} steamTarget={faceitSteamTarget} onSteamFriend={(username) => {
        if (!isCurrent()) return;
        setSteamTarget({ username });
        select("career");
      }} /></div>
    )}
    {!awaitingAccount && (active === "career" || visited.career) && (
      <div hidden={active !== "career"} className={active === "career" ? "space-y-5" : undefined}>
        <CareerComparison {...scope} steamTarget={steamTarget} onSteamFaceit={linked ? (steamId) => {
          if (!isCurrent()) return;
          setFaceitSteamTarget({ steamId });
          select("faceit");
        } : undefined} /><MatchMode />
      </div>
    )}
  </>;
}

export default function ComparePage() {
  const t = useT();
  const { sessionEpoch, profile, profileError } = useAccount();
  return (
    <div className="space-y-5 sm:space-y-7">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-line bg-surface p-5 sm:p-7">
        <div className="flex min-w-0 items-center gap-4">
          <span className="grid size-12 shrink-0 place-items-center rounded-xl border border-primary/45 bg-primary/12 text-primary">
            <GitCompareArrows size={24} aria-hidden="true" />
          </span>
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">{t("cmp.title")}</h1>
        </div>
        <Link href="/analytics" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-bg px-3 text-sm font-semibold text-primary hover:border-primary/50">
          {t("nav.analytics")} <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </header>
      {profileError ? <div className="card p-5" role="alert">{t("mp.loadErr")} <button className={smallButton} onClick={()=>location.reload()}>{t("r3.retry")}</button></div> :
      <ComparisonTabs key={sessionEpoch} linked={Boolean(profile?.faceit_id)}
        nickname={profile?.faceit_nickname || profile?.username || ""} accountReady={Boolean(profile)} />}
    </div>
  );
}
