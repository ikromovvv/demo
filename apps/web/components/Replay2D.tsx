"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { getHeatmap, getPositions, getUtility, type Heatmap, type RoundPositions, type UtilityData } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { replayStorageErrorKey, type ReplayStorageErrorKey } from "@/lib/replayStorage";

const SIZE = 640;
const PAD = 28;
const TRAIL = 6; // samples of fading trail behind each player
const COLORS = { T: "#f59e0b", CT: "#22d3ee", dead: "#6b7280", kill: "#ef4444" };
// World radii and default lifetimes (seconds) used when the demo gives no expiry event.
const KIND_COLOR = { smoke: "#cbd5e1", flash: "#ffffff", he: "#ef4444", fire: "#fb923c" } as const;
const SMOKE_R = 144, SMOKE_S = 18, FIRE_R = 110, FIRE_S = 7, FLASH_S = 0.6, HE_S = 0.8, BOOM_S = 1.5;

interface Radar { image: string; pos_x: number; pos_y: number; scale: number; size?: number }
/** Calibrated radar picture: the image covers world x from pos_x and y down from pos_y, `scale` units per pixel. */
function radarProjector(r: Radar) {
  const size = r.size ?? 1024, k = SIZE / size;
  return (x: number, y: number): [number, number] => [((x - r.pos_x) / r.scale) * k, ((r.pos_y - y) / r.scale) * k];
}

/** world → canvas, keeping the aspect ratio; world Y grows up, canvas Y grows down. */
function projector(b: [number, number, number, number]) {
  const [x0, y0, x1, y1] = b;
  const k = (SIZE - 2 * PAD) / Math.max(x1 - x0, y1 - y0, 1);
  const ox = (SIZE - (x1 - x0) * k) / 2, oy = (SIZE - (y1 - y0) * k) / 2;
  return (x: number, y: number): [number, number] => [ox + (x - x0) * k, SIZE - (oy + (y - y0) * k)];
}

type Pt = number[]; // x, y, yaw, hp (+ z, unused in 2D)
function at(arr: (Pt | null)[], i: number, f: number): Pt | null {
  const a = arr[i], b = arr[i + 1];
  if (a && b) return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2], f < 0.5 ? a[3] : b[3]];
  return a ?? b ?? null;
}

export function Replay2D({ matchId, rounds, me, previewTick }: {
  matchId: string; rounds: number[]; me: string; previewTick?: number;
}) {
  const titleId = useId();
  const t = useT();
  const [mode, setMode] = useState<"replay" | "heat" | "utility">("replay");
  const [round, setRound] = useState(rounds[0] ?? 1);
  const [data, setData] = useState<RoundPositions | null>(null);
  const [bounds, setBounds] = useState<[number, number, number, number] | null>(null);
  const [replayError, setReplayError] = useState<ReplayStorageErrorKey>();
  const [heatError, setHeatError] = useState<ReplayStorageErrorKey>();
  const [utilityError, setUtilityError] = useState<ReplayStorageErrorKey>();
  const [missing, setMissing] = useState(false);
  const [cur, setCur] = useState(0); // ticks since the first sample of the round
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(2);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [radar, setRadar] = useState<{ cfg: Radar; img: HTMLImageElement } | null>(null);
  const [heat, setHeat] = useState<Heatmap | null>(null);
  const [util, setUtil] = useState<UtilityData | null>(null);
  const [kind, setKind] = useState<string>("all");
  const [who, setWho] = useState(me);
  const [side, setSide] = useState("all");

  useEffect(() => {
    setData(null); setCur(0); setPlaying(false); setMissing(false); setReplayError(undefined);
    const controller = new AbortController();
    getPositions(matchId, round, controller.signal).then((d) => {
      if (controller.signal.aborted) return;
      if (!d.t.length) { setMissing(true); return; }
      setData(d);
      setBounds(d.bounds);
      setMissing(false);
      if (previewTick !== undefined && round === rounds[0]) {
        const first = d.t[0];
        setCur(Math.max(0, Math.min(d.t[d.t.length - 1] - first, previewTick - first - 3 * d.tickrate)));
      }
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return;
      const key = replayStorageErrorKey(error);
      setReplayError(key);
      setMissing(!key);
    });
    return () => controller.abort();
  }, [matchId, round, previewTick, rounds[0]]);
  useEffect(() => {
    if (mode !== "utility") return;
    const controller = new AbortController();
    setUtil(null); setUtilityError(undefined);
    getUtility(matchId, controller.signal).then((value) => {
      if (!controller.signal.aborted) setUtil(value);
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setUtilityError(replayStorageErrorKey(error));
    });
    return () => controller.abort();
  }, [mode, matchId]);
  useEffect(() => {
    if (mode !== "heat") return;
    const controller = new AbortController();
    setHeat(null); setHeatError(undefined);
    getHeatmap(matchId, who, side, controller.signal).then((value) => {
      if (!controller.signal.aborted) setHeat(value);
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setHeatError(replayStorageErrorKey(error));
    });
    return () => controller.abort();
  }, [mode, matchId, who, side]);

  const mapName = data?.map;
  useEffect(() => {
    if (!mapName) return;
    let dead = false;
    fetch("/radars/manifest.json").then((r) => r.json()).then((m: Record<string, Radar>) => {
      const cfg = m[mapName];
      if (!cfg || typeof cfg !== "object" || !cfg.image) return;
      const img = new Image();
      img.onload = () => { if (!dead) setRadar({ cfg, img }); };
      img.src = `/radars/${cfg.image}`;
    }).catch(() => {});
    return () => { dead = true; };
  }, [mapName]);

  const total = data ? data.t[data.t.length - 1] - data.t[0] : 0;
  useEffect(() => {
    if (!playing || !data) return;
    let raf = 0, last = performance.now();
    const loop = (now: number) => {
      const dt = (now - last) / 1000; last = now;
      setCur((c) => { const n = c + dt * data.tickrate * speed; if (n >= total) { setPlaying(false); return total; } return n; });
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playing, data, speed, total]);

  const seek = (tick: number) => { if (data) { setPlaying(false); setCur(Math.max(0, Math.min(total, tick - data.t[0] - 3 * data.tickrate))); } };
  const order = useMemo(() => (data ? [...data.t_players, ...data.ct_players] : []), [data]);

  useEffect(() => {
    const cv = canvas.current, ctx = cv?.getContext("2d");
    if (!cv || !ctx || !bounds) return;
    ctx.clearRect(0, 0, SIZE, SIZE);
    ctx.fillStyle = "#0b1020"; ctx.fillRect(0, 0, SIZE, SIZE);
    ctx.strokeStyle = "#1f2a44"; ctx.lineWidth = 1;
    if (!radar) for (let g = 1; g < 8; g++) { const p = (SIZE / 8) * g; ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, SIZE); ctx.moveTo(0, p); ctx.lineTo(SIZE, p); ctx.stroke(); }
    const P = radar ? radarProjector(radar.cfg) : projector(bounds);
    if (radar) ctx.drawImage(radar.img, 0, 0, SIZE, SIZE);

    if (mode === "heat") {
      if (!heat) return;
      const n = heat.grid.length, max = Math.max(1, ...heat.grid.flat());
      const [x0, y0, x1, y1] = heat.bounds;
      const cw = (x1 - x0) / n, ch = (y1 - y0) / n;
      heat.grid.forEach((row, gy) => row.forEach((c, gx) => {
        if (!c) return;
        const [ax, ay] = P(x0 + gx * cw, y0 + gy * ch), [bx, by] = P(x0 + (gx + 1) * cw, y0 + (gy + 1) * ch);
        ctx.fillStyle = `rgba(239, 68, 68, ${0.12 + 0.8 * Math.sqrt(c / max)})`;
        ctx.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax) + 1, Math.abs(by - ay) + 1);
      }));
      return;
    }
    if (mode === "utility") {
      if (!util) return;
      for (const th of util.throws) {
        if ((who && th.steamid !== who) || (kind !== "all" && th.kind !== kind)) continue;
        const [x, y] = P(th.x, th.y);
        ctx.fillStyle = KIND_COLOR[th.kind]; ctx.globalAlpha = 0.75; ctx.strokeStyle = "#0b1020"; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
      ctx.globalAlpha = 1;
      return;
    }
    if (!data) return;
    const step = data.step;
    const idx = Math.min(data.t.length - 2, Math.max(0, Math.floor(cur / step)));
    const f = Math.min(1, Math.max(0, (cur - idx * step) / step));
    const tickNow = data.t[0] + cur;
    const px = (x: number, y: number, r: number) => { const [ax, ay] = P(x, y), [bx] = P(x + r, y); return [ax, ay, Math.abs(bx - ax)] as const; };
    const hz = data.tickrate;
    // Utility and bomb underneath the players.
    let bomb: { x: number; y: number; t: number } | null = null;
    for (const e of data.events ?? []) {
      if (e.kind === "plant" && e.tick <= tickNow) bomb = { x: e.x, y: e.y, t: e.tick };
      if ((e.kind === "defuse" || e.kind === "explode") && e.tick <= tickNow) bomb = null;
    }
    for (const e of data.events ?? []) {
      const age = (tickNow - e.tick) / hz;
      if (age < 0) continue;
      if (e.kind === "smoke") {
        const end = e.end ?? e.tick + SMOKE_S * hz;
        if (tickNow > end) continue;
        const [x, y, r] = px(e.x, e.y, SMOKE_R), fade = Math.min(1, (end - tickNow) / hz / 2, age / 0.6);
        ctx.fillStyle = `rgba(200,205,215,${0.38 * fade})`; ctx.strokeStyle = `rgba(220,225,235,${0.7 * fade})`; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      } else if (e.kind === "fire") {
        const end = e.end ?? e.tick + FIRE_S * hz;
        if (tickNow > end) continue;
        const [x, y, r] = px(e.x, e.y, FIRE_R);
        ctx.fillStyle = "rgba(249,115,22,0.38)"; ctx.strokeStyle = "rgba(251,146,60,0.9)"; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      } else if (e.kind === "flash" && age <= FLASH_S) {
        const [x, y, r] = px(e.x, e.y, 90 + 200 * (age / FLASH_S));
        ctx.strokeStyle = `rgba(255,255,255,${1 - age / FLASH_S})`; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
      } else if (e.kind === "he" && age <= HE_S) {
        const [x, y, r] = px(e.x, e.y, 60 + 260 * (age / HE_S));
        ctx.fillStyle = `rgba(239,68,68,${0.45 * (1 - age / HE_S)})`;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
      } else if (e.kind === "explode" && age <= BOOM_S) {
        const [x, y, r] = px(e.x, e.y, 300 + 900 * (age / BOOM_S));
        ctx.strokeStyle = `rgba(239,68,68,${1 - age / BOOM_S})`; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
      } else if (e.kind === "defuse" && age <= BOOM_S) {
        const [x, y] = P(e.x, e.y);
        ctx.fillStyle = `rgba(34,197,94,${1 - age / BOOM_S})`; ctx.font = "bold 22px sans-serif"; ctx.textAlign = "center"; ctx.fillText("✓", x, y + 8);
      }
    }
    if (bomb) {
      const [x, y] = P(bomb.x, bomb.y), pulse = 0.5 + 0.5 * Math.sin(((tickNow - bomb.t) / hz) * 6);
      ctx.fillStyle = `rgba(239,68,68,${0.5 + 0.5 * pulse})`; ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.rect(x - 5, y - 5, 10, 10); ctx.fill(); ctx.stroke();
    }
    // kills in the last 1.5 s: attacker → victim line
    const pos = (sid: string) => at(data.p[sid] ?? [], idx, f);
    for (const k of data.kills) {
      const age = (tickNow - k.tick) / data.tickrate;
      if (age < 0 || age > 1.5 || !k.attacker) continue;
      const a = pos(k.attacker), v = pos(k.victim);
      if (!a || !v) continue;
      const [ax, ay] = P(a[0], a[1]), [vx, vy] = P(v[0], v[1]);
      ctx.strokeStyle = COLORS.kill; ctx.globalAlpha = 1 - age / 1.5; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(vx, vy); ctx.stroke(); ctx.globalAlpha = 1;
    }
    for (const sid of order) {
      const side = data.t_players.includes(sid) ? "T" : "CT";
      const arr = data.p[sid] ?? [];
      ctx.strokeStyle = COLORS[side]; ctx.lineWidth = 1.5;
      for (let j = Math.max(0, idx - TRAIL); j < idx; j++) {
        const a = arr[j], b = arr[j + 1];
        if (!a || !b || b[3] <= 0) continue;
        const [ax, ay] = P(a[0], a[1]), [bx, by] = P(b[0], b[1]);
        ctx.globalAlpha = 0.12 + 0.35 * ((j - (idx - TRAIL)) / TRAIL);
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
      }
      ctx.globalAlpha = 1;
      const p = at(arr, idx, f);
      if (!p) continue;
      const [x, y] = P(p[0], p[1]);
      const dead = p[3] <= 0;
      if (dead) {
        ctx.strokeStyle = COLORS.dead; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x - 5, y - 5); ctx.lineTo(x + 5, y + 5); ctx.moveTo(x + 5, y - 5); ctx.lineTo(x - 5, y + 5); ctx.stroke();
      } else {
        ctx.fillStyle = COLORS[side];
        ctx.beginPath(); ctx.arc(x, y, sid === me ? 7 : 5.5, 0, Math.PI * 2); ctx.fill();
        if (sid === me) { ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke(); }
        const yaw = (-p[2] * Math.PI) / 180; // world yaw is counter-clockwise with Y up; canvas Y is flipped
        ctx.strokeStyle = COLORS[side]; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(yaw) * 13, y + Math.sin(yaw) * 13); ctx.stroke();
      }
      ctx.fillStyle = dead ? COLORS.dead : "#e5e7eb"; ctx.font = "11px sans-serif"; ctx.textAlign = "center";
      ctx.fillText((data.names[sid] ?? sid).slice(0, 12), x, y - 10);
    }
  }, [cur, data, bounds, mode, heat, order, me, radar, util, who, kind]);

  if (missing && mode === "replay") return <section className="card p-5"><h2 className="font-semibold">{t("rp.title")}</h2><p className="mt-2 text-sm text-muted">{t("rp.none")}</p></section>;
  const storageError = mode === "replay" ? replayError : mode === "heat" ? heatError : utilityError;
  const secs = (v: number) => `${Math.floor(v / 60)}:${String(Math.floor(v % 60)).padStart(2, "0")}`;
  const players = data ? order.map((s) => [s, data.names[s] ?? s] as const) : [];
  return (
    <section aria-labelledby={titleId} className="card p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id={titleId} className="font-semibold">{t("rp.title")}</h2>
        <div role="tablist" className="flex rounded-xl border border-line bg-surface p-1 text-sm">
          {(["replay", "heat", "utility"] as const).map((k) => (
            <button key={k} role="tab" aria-selected={mode === k} onClick={() => { setMode(k); setPlaying(false); }}
              className={`rounded-lg px-3 py-1 ${mode === k ? "bg-primary font-semibold text-white" : "text-muted hover:text-ink"}`}>{t(`rp.${k}` as never)}</button>
          ))}
        </div>
      </div>
      {storageError ? <p role="alert" className="text-sm text-muted">{t(storageError)}</p> : <div className="flex flex-col gap-4 lg:flex-row">
        <canvas ref={canvas} width={SIZE} height={SIZE} role="img" aria-label={t("rp.alt")} className="aspect-square w-full max-w-[640px] rounded-xl border border-line" />
        <div className="min-w-0 flex-1 space-y-3 text-sm">
          {mode === "replay" ? (
            <>
              <label className="block">{t("rp.round")}
                <select value={round} onChange={(e) => setRound(Number(e.target.value))} className="mt-1 block rounded-lg border border-line bg-surface px-3 py-2">
                  {rounds.map((r) => <option key={r} value={r}>R{r}</option>)}
                </select>
              </label>
              <div className="flex items-center gap-3">
                <button onClick={() => { if (cur >= total) setCur(0); setPlaying((p) => !p); }} disabled={!data} aria-label={playing ? t("rp.pause") : t("rp.play")}
                  className="grid h-10 w-10 place-items-center rounded-full bg-primary text-white disabled:opacity-50">{playing ? <Pause size={18} /> : <Play size={18} />}</button>
                <input type="range" min={0} max={Math.max(total, 1)} value={cur} onChange={(e) => { setPlaying(false); setCur(Number(e.target.value)); }} aria-label={t("rp.seek")} className="flex-1 accent-primary" />
                <span className="font-mono text-xs text-muted">{data ? `${secs(cur / data.tickrate)} / ${secs(total / data.tickrate)}` : "—"}</span>
              </div>
              <div className="flex items-center gap-2">
                {t("rp.speed")}
                {[1, 2, 4].map((s) => <button key={s} onClick={() => setSpeed(s)} aria-pressed={speed === s} className={`rounded-md border px-2 py-0.5 text-xs ${speed === s ? "border-primary text-primary" : "border-line text-muted"}`}>{s}×</button>)}
              </div>
              {data && <p className="text-xs text-muted">{t("rp.winner", { w: data.winner || "?" })}</p>}
              {data && data.kills.length > 0 && (
                <div>
                  <p className="mb-1 text-xs font-semibold uppercase text-muted">{t("rp.kills", { n: data.kills.length })}</p>
                  <ul className="max-h-48 space-y-1 overflow-y-auto pr-1">
                    {data.kills.map((k, i) => {
                      const mine = k.attacker === me, died = k.victim === me;
                      return (
                        <li key={`${k.tick}-${i}`}>
                          <button onClick={() => seek(k.tick)} className={`flex w-full items-center gap-2 rounded-lg border px-2 py-1 text-left text-xs hover:border-primary ${mine ? "border-primary/60 bg-primary/10" : died ? "border-error/50" : "border-line"}`}>
                            <span className="font-mono text-muted">{secs((k.tick - data.t[0]) / data.tickrate)}</span>
                            <span className="min-w-0 flex-1 truncate">{data.names[k.attacker ?? ""] ?? "—"} → {data.names[k.victim] ?? "?"}</span>
                            <span className="text-muted">{k.weapon}{k.headshot ? " · HS" : ""}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </>
          ) : mode === "utility" ? (
            <>
              <label className="block">{t("rp.player")}
                <select value={who} onChange={(e) => setWho(e.target.value)} className="mt-1 block rounded-lg border border-line bg-surface px-3 py-2">
                  <option value="">{t("rp.everyone")}</option>
                  {(util?.players ?? []).map((p) => <option key={p.steamid} value={p.steamid}>{p.name}</option>)}
                </select>
              </label>
              <div className="flex flex-wrap gap-1.5" role="group" aria-label={t("rp.kind")}>
                {["all", "smoke", "flash", "he", "fire"].map((k) => (
                  <button key={k} onClick={() => setKind(k)} aria-pressed={kind === k}
                    className={`rounded-md border px-2 py-0.5 text-xs ${kind === k ? "border-primary text-primary" : "border-line text-muted"}`}>{t(`rp.k.${k}` as never)}</button>
                ))}
              </div>
              {util ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <caption className="sr-only">{t("rp.utilCap")}</caption>
                    <thead className="text-left text-muted"><tr>{[t("rp.player"), t("rp.k.flash"), t("rp.blinded"), t("rp.blindS"), t("rp.team"), t("rp.udmg")].map((h) => <th key={h} scope="col" className="px-2 py-1 font-semibold">{h}</th>)}</tr></thead>
                    <tbody className="divide-y divide-line font-mono">
                      {util.players.map((p) => (
                        <tr key={p.steamid} className={p.steamid === me ? "bg-primary/10" : ""}>
                          <th scope="row" className="max-w-[9rem] truncate px-2 py-1 text-left font-sans font-semibold">{p.name}</th>
                          <td className="px-2 py-1">{p.flashes}</td><td className="px-2 py-1">{p.enemies_blinded ?? "—"}</td><td className="px-2 py-1">{p.enemy_blind_s?.toFixed(1) ?? "—"}</td>
                          <td className={`px-2 py-1 ${p.team_blinded ? "text-warning" : ""}`}>{p.team_blinded ?? "—"}</td><td className="px-2 py-1">{p.utility_damage}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="text-xs text-muted">{t("rp.utilNone")}</p>}
            </>
          ) : (
            <>
              <label className="block">{t("rp.player")}
                <select value={who} onChange={(e) => setWho(e.target.value)} className="mt-1 block rounded-lg border border-line bg-surface px-3 py-2">
                  <option value="">{t("rp.everyone")}</option>
                  {(players.length ? players : me ? [[me, me] as const] : []).map(([s, n]) => <option key={s} value={s}>{n}</option>)}
                </select>
              </label>
              <label className="block">{t("rp.side")}
                <select value={side} onChange={(e) => setSide(e.target.value)} className="mt-1 block rounded-lg border border-line bg-surface px-3 py-2">
                  <option value="all">{t("rp.bothSides")}</option><option value="T">T</option><option value="CT">CT</option>
                </select>
              </label>
              <p className="text-xs text-muted">{heat ? t("rp.samples", { n: heat.samples }) : "…"}</p>
            </>
          )}
          <p className="text-xs text-muted">{radar ? t("rp.legendRadar") : t("rp.legend")}</p>
        </div>
      </div>}
    </section>
  );
}
