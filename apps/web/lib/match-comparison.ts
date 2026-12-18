import type { MatchListDto, PublicProfile } from "./api";
import type { PlayerStat, TeamInfo } from "./types";

export type ComparisonMatch = Pick<MatchListDto, "id" | "map_name" | "rounds_played" | "teams" | "played_at" | "mine"> & {
  players: PlayerStat[];
  rating_formula?: string;
};

export function comparisonNumber(value: number | null | undefined): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}

export type ScoredMetric = {
  left: number | null;
  right: number | null;
  digits?: number;
  direction?: "higher" | "lower";
  comparable?: boolean;
};

export function metricLeader(metric: ScoredMetric): "left" | "right" | "tie" | null {
  const { direction, digits = 0 } = metric;
  if (!direction || metric.comparable === false) return null;
  const a = comparisonNumber(metric.left), b = comparisonNumber(metric.right);
  if (a === null || b === null) return null;
  const format = new Intl.NumberFormat("en", { useGrouping: false, maximumFractionDigits: digits });
  if (format.format(a) === format.format(b)) return "tie";
  return (a > b) === (direction === "higher") ? "left" : "right";
}

export function comparisonTally(metrics: ScoredMetric[]) {
  const scores = { left: 0, right: 0, tie: 0 };
  for (const metric of metrics) {
    const leader = metricLeader(metric);
    if (leader) scores[leader] += 1;
  }
  return scores;
}

export function friendLookup(query: string, friends: { username: string; name: string }[]): string | null {
  const name = query.trim();
  if (!name) return null;
  const key = name.toLowerCase();
  if (friends.some((friend) => friend.username === name)) return name;
  const accounts = friends.filter((friend) => friend.username.toLowerCase() === key);
  if (accounts.length) return accounts.length === 1 ? accounts[0].username : null;
  const display = friends.filter((friend) => friend.name.toLowerCase() === key);
  return display.length === 1 ? display[0].username : display.length > 1 ? null : name;
}

export function publicCareer(profile: PublicProfile | null) {
  return profile?.sections?.stats === true && profile.stats ? profile.stats : null;
}

export function faceitComparePath(nickname: string) {
  return `/faceit/compare?nickname=${encodeURIComponent(nickname.trim())}`;
}

export function faceitCompareError(status: number | undefined) {
  if (status === 400) return "invalid";
  if (status === 404) return "missing";
  if (status === 429) return "limited";
  return "unavailable";
}

export function matchPlayers(players: PlayerStat[]) {
  return [...new Map(players.filter((player) => player.steamid).map((player) => [player.steamid, player])).values()];
}

export function playerTeam(teams: TeamInfo[], steamId: string) {
  const members = teams.filter((team) => team.players?.includes(steamId));
  return members.length === 1 ? members[0] : undefined;
}

export function defaultMatchPair(match: ComparisonMatch, players = matchPlayers(match.players)): [string, string] | null {
  if (players.length < 2) return null;
  const self = players.find((player) => player.steamid === match.mine?.steamid) ?? players.find((player) => player.is_me);
  const team = self ? playerTeam(match.teams, self.steamid) : undefined;
  const opponents = team && match.teams.length === 2
    ? players.filter((player) => {
      const other = playerTeam(match.teams, player.steamid);
      return other && other !== team;
    }) : [];
  const formula = match.rating_formula || players.find((player) => player.rating_formula)?.rating_formula;
  const compareRatings = Boolean(formula) && players.every((player) => !player.rating_formula || player.rating_formula === formula);
  const rank = (choices: PlayerStat[]) => [...choices].sort((a, b) => {
    const rating = compareRatings ? (comparisonNumber(b.rating) ?? -1) - (comparisonNumber(a.rating) ?? -1) : 0;
    return rating || (comparisonNumber(b.kills) ?? -1) - (comparisonNumber(a.kills) ?? -1);
  });
  const ordered = rank(players);
  const left = self ?? ordered[0];
  const right = rank(opponents)[0] ?? ordered.find((player) => player.steamid !== left.steamid);
  return right ? [left.steamid, right.steamid] : null;
}

export function comparableRatingFormula(left: PlayerStat, right: PlayerStat, fallback?: string) {
  const leftFormula = left.rating_formula || fallback;
  const rightFormula = right.rating_formula || fallback;
  return leftFormula && leftFormula === rightFormula ? leftFormula : null;
}

export function pairedBarWidths(left: number | null, right: number | null): [number, number] | null {
  const a = comparisonNumber(left);
  const b = comparisonNumber(right);
  if (a === null || b === null) return null;
  const scale = Math.max(a, b);
  return scale === 0 ? [0, 0] : [a / scale * 100, b / scale * 100];
}

export function compareMatchTeams(teams: TeamInfo[], players: PlayerStat[]) {
  if (teams.length !== 2) return null;
  const rosters = teams.map((team) => new Set(team.players ?? []));
  const first = rosters[0], second = rosters[1];
  const complete = first.size > 0 && second.size > 0
    && first.size + second.size === players.length
    && players.every((player) => first.has(player.steamid) !== second.has(player.steamid));

  return teams.map((team, index) => {
    const roster = rosters[index];
    const members = complete ? players.filter((player) => roster.has(player.steamid)) : [];
    const total = (field: "kills" | "deaths" | "assists") => {
      if (!members.length || members.some((player) => comparisonNumber(player[field]) === null)) return null;
      return members.reduce((sum, player) => sum + player[field], 0);
    };
    return {
      team,
      rounds: comparisonNumber(team.score),
      players: complete ? members.length : null,
      kills: total("kills"),
      deaths: total("deaths"),
      assists: total("assists"),
    };
  });
}
