/* Pure helpers: no React Native imports, so they run under `node --test`. */

export interface Team { name: string; players: string[]; score: number }
export interface Row { steamid: string; name: string; kills: number; deaths: number; assists: number; damage: number; rounds: number; rating?: number | null }

/** "http://192.168.1.5:8000" or ".../api/v1/" -> ".../api/v1". Returns null when it is not a usable address. */
export function apiBase(input: string): string | null {
  let s = input.trim().replace(/\/+$/, "");
  if (!s) return null;
  if (!/^[a-z]+:\/\//i.test(s)) s = `http://${s}`;
  const m = /^(https?):\/\/([^/\s?#@]+)(\/[^\s?#]*)?$/i.exec(s);
  if (!m) return null;
  return `${m[1].toLowerCase()}://${m[2]}${m[3] && m[3] !== "/" ? m[3] : "/api/v1"}`;
}

/** True for plain http to something that is not on the local network: the password would cross the internet unencrypted. */
export function insecureRemote(base: string): boolean {
  const m = /^http:\/\/(\[[^\]]*\]|[^:/]+)/i.exec(base);
  if (!m) return false;
  const h = m[1].toLowerCase();
  return !(h === "localhost" || h === "[::1]" || h.endsWith(".local") || /^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)\d/.test(h));
}

/** Score from the player's side first; `won` is null for a draw or when we do not know which team is theirs. */
export function score(teams: Team[], steamid: string | null | undefined): { mine: number; theirs: number; won: boolean | null } | null {
  if (teams.length < 2) return null;
  const i = teams.findIndex((t) => !!steamid && t.players.includes(steamid));
  const [a, b] = i === 1 ? [teams[1], teams[0]] : [teams[0], teams[1]];
  return { mine: a.score, theirs: b.score, won: i < 0 || a.score === b.score ? null : a.score > b.score };
}

export const adr = (r: Row): number | null => (r.rounds ? Math.round((r.damage / r.rounds) * 10) / 10 : null);

/** Players of each team, most kills first. */
export function board(teams: Team[], rows: Row[]): { team: Team; rows: Row[] }[] {
  return teams.map((team) => ({ team, rows: rows.filter((r) => team.players.includes(r.steamid)).sort((a, b) => b.kills - a.kills || a.deaths - b.deaths) }));
}

export const show = (v: number | null | undefined, digits = 0): string => (v === null || v === undefined ? "–" : v.toFixed(digits));

/** "de_mirage" -> "Mirage". */
export const mapLabel = (map: string): string => {
  const s = map.replace(/^de_/, "");
  return s ? s[0].toUpperCase() + s.slice(1) : map;
};

const pad = (n: number) => String(n).padStart(2, "0");
export const day = (iso: string): string => { const d = new Date(iso); return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`; };
export const clock = (iso: string): string => { const d = new Date(iso); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };

/** Newest first, cut into one group per calendar day. */
export function byDay<T extends { created_at: string; played_at: string | null }>(items: T[]): { day: string; items: T[] }[] {
  const at = (x: T) => x.played_at ?? x.created_at;
  const out: { day: string; items: T[] }[] = [];
  for (const item of [...items].sort((a, b) => +new Date(at(b)) - +new Date(at(a)))) {
    const d = day(at(item));
    const last = out[out.length - 1];
    if (last && last.day === d) last.items.push(item); else out.push({ day: d, items: [item] });
  }
  return out;
}

/** Points of a trend line inside a w×h box with padding p; a flat series sits on the bottom edge. */
export function trend(values: number[], w: number, h: number, p: number): { x: number; y: number }[] {
  const lo = Math.min(...values), span = Math.max(...values) - lo || 1;
  return values.map((v, i) => ({ x: values.length < 2 ? w / 2 : p + (i * (w - 2 * p)) / (values.length - 1), y: h - p - ((v - lo) / span) * (h - 2 * p) }));
}
