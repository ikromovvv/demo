import { ApiError, type Api, type Positions } from "./api.ts";
import { replayStorageErrorKey, type ReplayStorageErrorKey } from "./replayStorage.ts";

export type RoundData = Positions & { map: string };
export type RoundResult = { data: RoundData } | { error: "missing" | "failed" | ReplayStorageErrorKey };

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function isRoundData(value: Record<string, unknown>): value is Record<string, unknown> & RoundData {
  return typeof value.map === "string"
    && typeof value.tickrate === "number" && Number.isFinite(value.tickrate) && value.tickrate > 0
    && typeof value.step === "number" && Number.isFinite(value.step) && value.step > 0
    && Array.isArray(value.bounds) && value.bounds.length === 4 && value.bounds.every(Number.isFinite)
    && Array.isArray(value.t) && value.t.every(Number.isFinite)
    && [value.t_players, value.ct_players].every((side) => Array.isArray(side) && side.every((id) => typeof id === "string"))
    && isRecord(value.p)
    && isRecord(value.names) && Object.values(value.names).every((name) => typeof name === "string")
    && Array.isArray(value.kills) && value.kills.every((kill: unknown) => isRecord(kill)
      && Number.isFinite(kill.tick) && (kill.attacker === null || typeof kill.attacker === "string")
      && typeof kill.victim === "string" && typeof kill.weapon === "string")
    && Array.isArray(value.events) && value.events.every((event: unknown) => isRecord(event)
      && Number.isFinite(event.tick) && typeof event.kind === "string"
      && Number.isFinite(event.x) && Number.isFinite(event.y)
      && (event.end == null || Number.isFinite(event.end)));
}

export function loadRoundReplay(
  api: Pick<Api, "call" | "token" | "isCurrentToken">,
  matchId: number,
  round: string,
  publish: (result: RoundResult) => void,
  timeoutMs = 15_000,
) {
  const controller = new AbortController();
  const token = api.token;
  let settled = false;

  function finish(result: RoundResult) {
    if (settled) return;
    settled = true;
    clearTimeout(timer);
    if (api.isCurrentToken(token)) publish(result);
  }

  const timer = setTimeout(() => {
    controller.abort();
    finish({ error: "failed" });
  }, timeoutMs);
  if (api.isCurrentToken(token)) {
    void api.call<unknown>(`/matches/${matchId}/positions?round=${round}`, undefined, "GET", controller.signal)
      .then((data) => {
        if (settled || !api.isCurrentToken(token)) return;
        if (!isRecord(data) || !Array.isArray(data.t)) return finish({ error: "failed" });
        if (data.bounds === null || !data.t.length) return finish({ error: "missing" });
        if (!isRoundData(data)) return finish({ error: "failed" });
        finish({ data });
      })
      .catch((error: unknown) => finish({
        error: replayStorageErrorKey(error) ?? (error instanceof ApiError && error.status === 404 ? "missing" : "failed"),
      }));
  }
  return () => {
    settled = true;
    clearTimeout(timer);
    controller.abort();
  };
}

export function replaySeek(tick: number, first: number, total: number, tickrate: number) {
  return Math.max(0, Math.min(total, tick - first - 3 * tickrate));
}

export function replayClock(offset: number, tickrate: number) {
  const seconds = Math.floor(Math.max(0, offset) / tickrate);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function killTimeline(data: RoundData, unknown: string) {
  const name = (id: string | null) => {
    const label = id && data.names[id];
    return (typeof label === "string" && label.trim()) || unknown;
  };
  return data.kills.filter((kill) => Number.isFinite(kill.tick))
    .sort((a, b) => a.tick - b.tick)
    .map((kill) => ({
      tick: kill.tick,
      description: [`${name(kill.attacker)} → ${name(kill.victim)}`, kill.weapon].filter(Boolean).join(" · "),
      time: replayClock(kill.tick - data.t[0], data.tickrate),
    }));
}

export function lastBombEnd(events: Positions["events"], now: number) {
  let terminal = -Infinity;
  for (const event of events) {
    if ((event.kind === "defuse" || event.kind === "explode") && event.tick <= now) {
      terminal = Math.max(terminal, event.tick);
    }
  }
  return terminal;
}
