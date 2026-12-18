"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Bomb, CircleDollarSign, Crosshair, Layers, Maximize, Minus, Pause, Play, Plus, Shield } from "lucide-react";
import { getHeatmap, getPositions, getUtility, type Heatmap, type RoundPositions, type UtilityData } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { createPathBackdrop, tacticalFrame } from "@/lib/path-backdrop";
import { mapLabel } from "@/lib/data";
import { calibratedRadarProjector, equipmentAtSample, panRadar, placeRadarLabels, RADAR_HOME, RADAR_MAX_ZOOM, radarRoundEnd, radarSample, radarTimeline, readRadarCalibration, sampleAtTick, zoomRadar, type RadarCalibration } from "@/lib/replayHud";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { replayStorageErrorKey, type ReplayStorageErrorKey } from "@/lib/replayStorage";

const SIZE = 640;

const TRAIL = 6; // samples of fading trail behind each player
const COLORS = { T: "#f59e0b", CT: "#22d3ee", neutral: "#c4b5fd", dead: "#6b7280", kill: "#ef4444" };
// World radii and default lifetimes (seconds) used when the demo gives no expiry event.
const KIND_COLOR = { smoke: "#cbd5e1", flash: "#ffffff", he: "#ef4444", fire: "#fb923c" } as const;
const SMOKE_R = 144, SMOKE_S = 18, FIRE_R = 110, FIRE_S = 7, FLASH_S = 0.6, HE_S = 0.8, BOOM_S = 1.5;
const hudText = {
  en: { money: "In-game money", armor: "Armor", weapon: "Active weapon", utility: "Grenades carried", ammo: "Magazine rounds", schematic: "Observed movement schematic. A calibrated radar image is unavailable." },
  uz: { money: "O‘yindagi pul", armor: "Zirh", weapon: "Qo‘ldagi qurol", utility: "Olib yurilgan granatalar", ammo: "Magazindagi o‘qlar", schematic: "Qayd etilgan harakat sxemasi. Kalibrlangan radar tasviri mavjud emas." },
  ru: { money: "Игровые деньги", armor: "Броня", weapon: "Активное оружие", utility: "Гранаты в инвентаре", ammo: "Патроны в магазине", schematic: "Схема наблюдавшихся перемещений. Калиброванное изображение радара недоступно." },
  tr: { money: "Oyun içi para", armor: "Zırh", weapon: "Aktif silah", utility: "Taşınan bombalar", ammo: "Şarjördeki mermiler", schematic: "Kaydedilen hareket şeması. Kalibre edilmiş radar görseli yok." },
  es: { money: "Dinero del juego", armor: "Armadura", weapon: "Arma activa", utility: "Granadas en el inventario", ammo: "Balas en el cargador", schematic: "Esquema de movimientos registrados. No hay una imagen de radar calibrada." },
  pt: { money: "Dinheiro no jogo", armor: "Colete", weapon: "Arma ativa", utility: "Granadas no inventário", ammo: "Balas no carregador", schematic: "Esquema dos movimentos registrados. A imagem calibrada do radar está indisponível." },
  de: { money: "Spielgeld", armor: "Rüstung", weapon: "Aktive Waffe", utility: "Granaten im Inventar", ammo: "Patronen im Magazin", schematic: "Schematische Darstellung der erfassten Bewegung. Ein kalibriertes Radarbild fehlt." },
  fr: { money: "Argent en jeu", armor: "Armure", weapon: "Arme active", utility: "Grenades transportées", ammo: "Munitions dans le chargeur", schematic: "Schéma des déplacements observés. Aucune image radar calibrée n’est disponible." },
};

const secs = (v: number) => `${Math.floor(v / 60)}:${String(Math.floor(v % 60)).padStart(2, "0")}`;

export function Replay2D({ matchId, rounds, me, previewTick, initialRound, onRound, winners, cursor }: {
  cursor?:{current:{round:number;tick:number}|null};
  winners?:(string|null)[];
  initialRound?:number; onRound?:(round:number)=>void;
  matchId: string; rounds: number[]; me: string; previewTick?: number;
}) {
  const titleId = useId();
  const { t, lang } = useI18n();
  const hud = hudText[lang];
  const { number } = useRegionalFormats();
  const [focus,setFocus] = useState("");
  const [mode, setMode] = useState<"replay" | "heat" | "utility">("replay");
  const [round, setRound] = useState(initialRound ?? rounds[0] ?? 1);
  const [data, setData] = useState<RoundPositions | null>(null);
  const [bounds, setBounds] = useState<[number, number, number, number] | null>(null);
  const [replayError, setReplayError] = useState<ReplayStorageErrorKey>();
  const [heatError, setHeatError] = useState<ReplayStorageErrorKey>();
  const [utilityError, setUtilityError] = useState<ReplayStorageErrorKey>();
  const [missing, setMissing] = useState(false);
  const [cur, setCur] = useState(0); // ticks since the first sample of the round
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const playhead = useRef(0);
  const moveCursor = useCallback((position: number) => {
    playhead.current = position;
    setCur(position);
  }, []);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [hudScale, setHudScale] = useState(1);
  const [view, setView] = useState(RADAR_HOME);
  const drag = useRef<{ id: number; x: number; y: number } | null>(null);
  const [radarAsset, setRadarAsset] = useState<{ match: string; map: string; asset: { cfg: RadarCalibration; img: HTMLImageElement } | null }>();
  const [pathHeat, setPathHeat] = useState<{ match: string; heat: Heatmap }>();
  const [heat, setHeat] = useState<Heatmap | null>(null);
  const [util, setUtil] = useState<UtilityData | null>(null);
  const [kind, setKind] = useState<string>("all");
  const [who, setWho] = useState(me);
  const [side, setSide] = useState("all");
  const storageError = mode === "replay" ? replayError : mode === "heat" ? heatError : utilityError;

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const resize = () => {
      const width = element.clientWidth;
      if (width > 0) setHudScale(Math.max(1, Math.min(2.5, SIZE / width)));
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    return () => observer.disconnect();
  }, [storageError]);

  useEffect(() => {
    setData(null); moveCursor(0); setPlaying(false); setMissing(false); setReplayError(undefined);
    const controller = new AbortController();
    getPositions(matchId, round, controller.signal).then((d) => {
      if (controller.signal.aborted) return;
      if (!d.t.length) { setMissing(true); return; }
      setData(d);
      setBounds(d.bounds);
      setMissing(false);
      const duration = radarRoundEnd(d) - d.t[0];
      if (cursor?.current?.round === round) {
        moveCursor(Math.max(0, Math.min(duration, cursor.current.tick-d.t[0])));
      } else if (previewTick !== undefined && round === (initialRound ?? rounds[0])) {
        const first = d.t[0];
        moveCursor(Math.max(0, Math.min(duration, previewTick - first - 3 * d.tickrate)));
      }
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return;
      const key = replayStorageErrorKey(error);
      setReplayError(key);
      setMissing(!key);
    });
    return () => controller.abort();
  }, [matchId, round, previewTick, initialRound, rounds[0], moveCursor, cursor]);
  useEffect(()=>{
    if (cursor && data && data.round===round) cursor.current={round,tick:data.t[0]+cur};
  },[cursor,data,round,cur]);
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
  const radar = radarAsset?.match === matchId ? radarAsset.asset : null;
  const missingRadar = radarAsset?.match === matchId && radarAsset.asset === null;
  const aggregate = pathHeat?.match === matchId ? pathHeat.heat : null;
  useEffect(() => { setView(RADAR_HOME); drag.current = null; }, [matchId]);
  useEffect(() => {
    if (!mapName || radarAsset?.match === matchId && radarAsset.map === mapName) return;
    const controller = new AbortController();
    const settle = (asset: { cfg: RadarCalibration; img: HTMLImageElement } | null) => {
      if (!controller.signal.aborted) setRadarAsset({ match: matchId, map: mapName, asset });
    };
    fetch("/radars/manifest.json", { signal: controller.signal }).then((r) => r.json()).then((m: Record<string, unknown> | null) => {
      const cfg = readRadarCalibration(m?.[mapName]);
      if (!cfg) { settle(null); return; }
      const img = new Image();
      img.onload = () => settle(img.naturalWidth === cfg.size && img.naturalHeight === cfg.size ? { cfg, img } : null);
      img.onerror = () => settle(null);
      img.src = `/radars/${cfg.image}`;
    }).catch(() => settle(null));
    return () => controller.abort();
  }, [mapName, matchId, radarAsset]);
  useEffect(() => {
    if (!missingRadar) return;
    const controller = new AbortController();
    getHeatmap(matchId, "", "all", controller.signal).then((heat) => {
      if (!controller.signal.aborted) setPathHeat({ match: matchId, heat });
    }).catch(() => {});
    return () => controller.abort();
  }, [matchId, missingRadar]);

  const extent = aggregate?.bounds ?? bounds;
  const baseProjection = useMemo(() => {
    if (radar) return calibratedRadarProjector(radar.cfg, SIZE);
    return extent ? tacticalFrame(extent,SIZE).project : null;
  }, [radar, extent]);
  const backdrop = useMemo(() =>
    !radar && aggregate && baseProjection ? createPathBackdrop(aggregate, tacticalFrame(aggregate.bounds,SIZE*2).project, SIZE*2) : null,
  [radar, aggregate, baseProjection]);

  const total = data ? radarRoundEnd(data) - data.t[0] : 0;
  useEffect(() => {
    if (!playing || !data || data.tickrate <= 0) return;
    let raf = 0, last = performance.now();
    const loop = (now: number) => {
      const dt = (now - last) / 1000; last = now;
      moveCursor(Math.min(total, playhead.current + dt * data.tickrate * speed));
      if (playhead.current >= total) setPlaying(false);
      else raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playing, data, speed, total, moveCursor]);

  const seek = (tick: number) => { if (data) { setPlaying(false); moveCursor(Math.max(0, Math.min(total, tick - data.t[0]))); } };
  const order = useMemo(() => data ? [...new Set([...data.t_players, ...data.ct_players, ...Object.keys(data.p)])] : [], [data]);
  const timeline = useMemo(() => data ? radarTimeline(data) : [], [data]);

  useEffect(() => {
    const cv = canvas.current, ctx = cv?.getContext("2d");
    if (!cv || !ctx) return;
    ctx.setTransform(2,0,0,2,0,0);
    ctx.clearRect(0, 0, SIZE, SIZE);
    ctx.fillStyle = "#0b1020"; ctx.fillRect(0, 0, SIZE, SIZE);
    if (!baseProjection) return;
    ctx.strokeStyle = "#1f2a44"; ctx.lineWidth = 1;
    const image = radar?.img ?? backdrop;
    if (image) ctx.drawImage(image, view.x, view.y, SIZE * view.zoom, SIZE * view.zoom);
    else for (let g = 1; g < 8; g++) {
      const p = (SIZE / 8) * g * view.zoom;
      ctx.beginPath(); ctx.moveTo(p + view.x, 0); ctx.lineTo(p + view.x, SIZE);
      ctx.moveTo(0, p + view.y); ctx.lineTo(SIZE, p + view.y); ctx.stroke();
    }
    const P = (x: number, y: number) => {
      const [px, py] = baseProjection(x, y);
      return [px * view.zoom + view.x, py * view.zoom + view.y] as const;
    };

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
    if (!data || data.tickrate <= 0) return;
    const tickNow = data.t[0] + cur;
    const { index: idx, fraction: f } = sampleAtTick(data.t, tickNow);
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
    const pos = (sid: string) => radarSample(data.p[sid] ?? [], idx, f);
    for (const k of data.kills) {
      const age = (tickNow - k.tick) / data.tickrate;
      if (age < 0 || age > 1.5 || !k.attacker) continue;
      const a = pos(k.attacker), v = pos(k.victim);
      if (!a || !v) continue;
      const [ax, ay] = P(a[0], a[1]), [vx, vy] = P(v[0], v[1]);
      ctx.strokeStyle = COLORS.kill; ctx.globalAlpha = 1 - age / 1.5; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(vx, vy); ctx.stroke(); ctx.globalAlpha = 1;
    }
    const markers = [];
    const labelHeight = 19 * hudScale;
    const radius = 8.5 * hudScale;
    for (const sid of order) {
      const t = data.t_players.includes(sid), ct = data.ct_players.includes(sid);
      const side = t === ct ? "neutral" : t ? "T" : "CT";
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
      const p = pos(sid);
      if (!p) continue;
      const [x, y] = P(p[0], p[1]);
      if (!Number.isFinite(x) || !Number.isFinite(y) || x < 0 || x > SIZE || y < 0 || y > SIZE) continue;
      const dead = p[3] <= 0;
      const color = dead ? COLORS.dead : COLORS[side];
      const own = sid === (focus || me);
      if (dead) {
        ctx.fillStyle = "#0a111e"; ctx.strokeStyle = color; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(x, y, radius, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x - 5, y - 5); ctx.lineTo(x + 5, y + 5); ctx.moveTo(x + 5, y - 5); ctx.lineTo(x - 5, y + 5); ctx.stroke();
      } else {
        ctx.fillStyle = "#0a111e";
        ctx.strokeStyle = own ? "#fff" : color;
        ctx.lineWidth = own ? 2.5 : 2;
        ctx.beginPath(); ctx.arc(x, y, radius, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = color;
        ctx.beginPath(); ctx.arc(x, y, 4 * hudScale, 0, Math.PI * 2); ctx.fill();
        if (Number.isFinite(p[2])) {
          const yaw = (-p[2] * Math.PI) / 180;
          if (own) {
            const cone=ctx.createRadialGradient(x,y,radius,x,y,78*hudScale);
            cone.addColorStop(0,color+"88"); cone.addColorStop(1,color+"00");
            ctx.beginPath();ctx.moveTo(x,y);ctx.arc(x,y,78*hudScale,yaw-.68,yaw+.68);ctx.closePath();
            ctx.fillStyle=cone;ctx.fill();ctx.fillStyle=color;
          }
          ctx.save();
          ctx.translate(x, y); ctx.rotate(yaw);
          ctx.scale(hudScale, hudScale);
          ctx.beginPath(); ctx.moveTo(18, 0); ctx.lineTo(10, -4); ctx.lineTo(10, 4); ctx.closePath();
          ctx.strokeStyle = "#0a111e"; ctx.lineWidth = 1.5; ctx.stroke(); ctx.fill();
          ctx.restore();
        }
      }
      ctx.font = `600 ${12 * hudScale}px sans-serif`;
      const name = Array.from(data.names[sid] || "—").slice(0, 18).join("");
      if (focus && !own) continue;
      markers.push({ x, y, width: Math.min(124 * hudScale, Math.ceil(ctx.measureText(name).width) + 16 * hudScale), name, color, dead, own, hp: p[3] });
    }
    markers.sort((a, b) => Number(b.own) - Number(a.own) || Number(a.dead) - Number(b.dead));
    const labels = placeRadarLabels(markers, SIZE, labelHeight, 14 * hudScale);
    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    for (let i = 0; i < markers.length; i++) {
      const label = labels[i];
      if (!label) continue;
      const marker = markers[i];
      ctx.strokeStyle = marker.color; ctx.lineWidth = 1; ctx.globalAlpha = 0.48;
      const cx = label.x + label.w / 2, cy = label.y + label.h / 2;
      const distance = Math.hypot(cx - marker.x, cy - marker.y);
      const offset = Math.min(1, radius / Math.max(1, distance));
      ctx.beginPath(); ctx.moveTo(marker.x + (cx - marker.x) * offset, marker.y + (cy - marker.y) * offset); ctx.lineTo(cx, cy); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (let i = 0; i < markers.length; i++) {
      const label = labels[i];
      if (!label) continue;
      const marker = markers[i];
      ctx.fillStyle = "rgba(10,17,30,0.95)";
      ctx.beginPath(); ctx.roundRect(label.x, label.y, label.w, label.h, 4); ctx.fill();
      ctx.fillStyle = marker.dead ? "#c0c7d3" : "#f0f5ff";
      ctx.fillText(marker.name, label.x + 8 * hudScale, label.y + 9 * hudScale, label.w - 16 * hudScale);
      if (!marker.dead && Number.isFinite(marker.hp)) {
        ctx.fillStyle = marker.color;
        ctx.fillRect(label.x + 5 * hudScale, label.y + 16 * hudScale,
          (label.w - 10 * hudScale) * Math.min(1, Math.max(0, marker.hp / 100)), 2 * hudScale);
      }
    }
    ctx.textBaseline = "alphabetic";
  }, [focus, cur, data, mode, heat, order, me, radar, util, who, kind, view, hudScale, baseProjection, backdrop, storageError]);
  const players = data ? order.map((s) => [s, data.names[s] ?? s] as const) : [];
  const time = data && data.tickrate > 0 ? `${secs(cur / data.tickrate)} / ${secs(total / data.tickrate)}` : "—";
  const frame = data && sampleAtTick(data.t,data.t[0]+cur);
  const teamCard = (team:"T"|"CT",ids:string[]) => {
    if (!data || !frame) return null;
    const rows = ids.map((id) => ({
      id,
      hp: data.p[id]?.[frame.index]?.[3],
      equipment: equipmentAtSample(data.equipment?.[id], frame.index),
    }));
    const color=COLORS[team];
    return <div className="min-w-0 rounded-xl border border-line bg-bg/60 p-2">
      <div className="mb-1 flex items-center justify-between px-1 text-xs font-bold" style={{color}}>
        {team}<span>{rows.filter(r=>r.hp!=null && r.hp>0).length} / {rows.length}</span>
      </div>
      {rows.map(({id,hp,equipment})=><button key={id} aria-pressed={focus===id} onClick={()=>setFocus(id===focus?"":id)}
        className={`block w-full rounded-md px-1.5 py-1.5 text-xs hover:bg-white/10 ${id===focus?"bg-white/15":""}`}>
        <span className="flex items-center justify-between gap-1"><span className={`truncate ${id===me?"font-bold text-white":hp?"text-ink":"text-muted"}`}>{data.names[id]||"—"}</span>
        <span className="font-mono" style={{color:hp?color:"#91a0af"}}>{hp ?? "–"}</span></span>
        <span className="mt-1 block h-0.5 rounded bg-white/10"><span className="block h-full rounded" style={{backgroundColor:color,width:Math.max(0,Math.min(hp??0,100))+"%"}}/></span>
        {equipment && <span className="mt-1.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-left text-[10px] leading-4 text-muted">
          {equipment[2] && <span title={hud.weapon} className="inline-flex min-w-0 items-center gap-1 text-ink">
            <Crosshair aria-hidden="true" className="size-3 shrink-0" /><span className="max-w-full truncate">{equipment[2].replace(/^weapon_/, "").replaceAll("_", " ")}</span>
          </span>}
          {equipment[0] !== null && <span title={hud.money} aria-label={`${hud.money}: ${number(equipment[0])}`} className="inline-flex items-center gap-0.5 font-mono tabular-nums">
            <CircleDollarSign aria-hidden="true" className="size-3" />{number(equipment[0])}
          </span>}
          {equipment[1] !== null && <span title={hud.armor} aria-label={`${hud.armor}: ${number(equipment[1])}`} className="inline-flex items-center gap-0.5 font-mono tabular-nums">
            <Shield aria-hidden="true" className="size-3" />{number(equipment[1])}
          </span>}
          {equipment[3] !== null && <span title={hud.utility} aria-label={`${hud.utility}: ${number(equipment[3])}`} className="inline-flex items-center gap-0.5 font-mono tabular-nums">
            <Bomb aria-hidden="true" className="size-3" />{number(equipment[3])}
          </span>}
          {equipment[4] !== null && <span title={hud.ammo} aria-label={`${hud.ammo}: ${number(equipment[4])}`} className="inline-flex items-center gap-0.5 font-mono tabular-nums">
            <Layers aria-hidden="true" className="size-3" />{number(equipment[4])}
          </span>}
        </span>}
      </button>)}
    </div>;
  };
  const canPlay = Boolean(data && data.tickrate > 0 && total > 0);
  const zoom = (change: number) => setView((previous) => zoomRadar(previous, previous.zoom + change, SIZE));
  return (
    <section aria-labelledby={titleId} className="card p-3 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/25 bg-linear-to-r from-primary/15 to-cyan/7 px-3 py-2.5 sm:px-4">
        <div>
          <h2 id={titleId} className="font-semibold">{t("rp.title")}</h2>
          {mapName && <p className="text-xs text-muted">{mapLabel(mapName)}</p>}
        </div>
        <div role="tablist" aria-labelledby={titleId} className="flex rounded-xl border border-line bg-bg/60 p-1 text-sm">
          {(["replay", "heat", "utility"] as const).map((k) => (
            <button key={k} role="tab" aria-selected={mode === k} onClick={() => { setMode(k); setPlaying(false); }}
              className={`rounded-lg px-3 py-1 ${mode === k ? "bg-primary font-semibold text-white" : "text-muted hover:text-ink"}`}>{t(`rp.${k}` as never)}</button>
          ))}
        </div>
      </div>
      {mode==="replay" && rounds.length>1 && <div role="group" aria-label={t("rp.round")} className="mb-3 flex flex-wrap gap-1">
        {rounds.map((n,i)=><button key={n} aria-pressed={round===n} onClick={()=>{setRound(n);onRound?.(n);setFocus("");}}
          className="min-h-9 min-w-9 rounded-lg border-b-[3px] bg-elevated px-2 text-xs font-bold tabular-nums hover:bg-white/20 aria-pressed:bg-primary"
          style={{borderColor:winners?.[i]==="CT"?COLORS.CT:winners?.[i]==="T"?COLORS.T:"transparent"}}>{n}</button>)}
      </div>}
      {storageError ? <p role="alert" className="text-sm text-muted">{t(storageError)}</p> : <div className="flex flex-col gap-4 lg:flex-row">
        <div className="min-w-0 w-full max-w-[640px] lg:flex-[1.6]">
          <canvas ref={canvas} width={SIZE*2} height={SIZE*2} role="img" tabIndex={0} aria-label={t("rp.alt")}
            className={`block aspect-square w-full rounded-xl border border-line bg-bg ${view.zoom > 1 ? "touch-none cursor-grab active:cursor-grabbing" : ""}`}
            onPointerDown={(event) => {
              if (view.zoom <= 1 || event.button !== 0 || drag.current) return;
              event.currentTarget.setPointerCapture(event.pointerId);
              drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
            }}
            onPointerMove={(event) => {
              const last = drag.current;
              if (!last || last.id !== event.pointerId) return;
              const scale = SIZE / event.currentTarget.getBoundingClientRect().width;
              const x = (event.clientX - last.x) * scale, y = (event.clientY - last.y) * scale;
              drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
              setView((previous) => panRadar(previous, x, y, SIZE));
            }}
            onLostPointerCapture={() => { drag.current = null; }}
            onKeyDown={(event) => {
              if (event.key === "+" || event.key === "=" || event.key === "-") {
                event.preventDefault(); zoom(event.key === "-" ? -0.25 : 0.25);
              } else if (event.key === "Home") {
                event.preventDefault(); setView(RADAR_HOME);
              } else if (view.zoom > 1 && ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) {
                event.preventDefault();
                const x = event.key === "ArrowLeft" ? 30 : event.key === "ArrowRight" ? -30 : 0;
                const y = event.key === "ArrowUp" ? 30 : event.key === "ArrowDown" ? -30 : 0;
                setView((previous) => panRadar(previous, x, y, SIZE));
              }
            }} />
          {mode === "replay" && missingRadar && <p className="mt-2 text-xs leading-relaxed text-muted">{hud.schematic}</p>}
          <div className="mt-2 flex items-center gap-2 text-xs" role="group" aria-label={t("r3.follow")}>
            <button type="button" onClick={() => zoom(-0.25)} disabled={view.zoom <= 1} aria-label={`${t("r3.follow")} −`}
              className="grid size-9 place-items-center rounded-lg border border-line hover:border-cyan disabled:opacity-40"><Minus size={16} aria-hidden="true" /></button>
            <button type="button" onClick={() => zoom(0.25)} disabled={view.zoom >= RADAR_MAX_ZOOM} aria-label={`${t("r3.follow")} +`}
              className="grid size-9 place-items-center rounded-lg border border-line hover:border-cyan disabled:opacity-40"><Plus size={16} aria-hidden="true" /></button>
            <span className="font-mono text-muted">{number(view.zoom, { maximumFractionDigits: 2 })}×</span>
            <button type="button" onClick={() => setView(RADAR_HOME)} disabled={view.zoom <= 1}
              className="ml-auto inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-line px-2.5 hover:border-cyan disabled:opacity-40">
              <Maximize size={15} aria-hidden="true" /> {t("r3.fit")}
            </button>
          </div>
        </div>
        <div className="min-w-0 flex-1 space-y-3 text-sm">
          {mode === "replay" ? (
            <>
              <label className="block">{t("rp.round")}
                <select value={round} onChange={(e) => {setRound(Number(e.target.value)); onRound?.(Number(e.target.value)); setFocus("");}} className="mt-1 block rounded-lg border border-line bg-surface px-3 py-2">
                  {rounds.map((r) => <option key={r} value={r}>R{r}</option>)}
                </select>
              </label>
              {missing && <p role="status" className="text-xs text-muted">{t("rp.none")}</p>}
              {!data && !missing && <p role="status" className="text-xs text-muted">{t("mp.loading")}</p>}
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-bg/50 p-2.5">
                <button onClick={() => { if (cur >= total) moveCursor(0); setPlaying((p) => !p); }} disabled={!canPlay} aria-label={playing ? t("rp.pause") : t("rp.play")}
                  className="grid size-9 shrink-0 place-items-center rounded-full bg-primary text-white disabled:opacity-50">{playing ? <Pause size={16} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}</button>
                <div className="min-w-20 flex-1">
                  {data && total > 0 && <div aria-hidden="true" className="relative mx-2 h-2">
                    {timeline.map((event, i) => <span key={i} className="absolute bottom-0 h-1 w-px" style={{
                      left: `${(event.tick - data.t[0]) / total * 100}%`,
                      background: event.kind === "kill" ? COLORS.kill : event.kind in KIND_COLOR ? KIND_COLOR[event.kind as keyof typeof KIND_COLOR] : COLORS.CT,
                    }} />)}
                  </div>}
                  <input type="range" min={0} max={Math.max(total, 1)} value={cur} disabled={!canPlay}
                    onChange={(e) => { setPlaying(false); moveCursor(Number(e.target.value)); }} aria-label={t("rp.seek")}
                    aria-valuetext={time} className="block w-full accent-primary disabled:opacity-50" />
                </div>
                <span className="shrink-0 font-mono text-xs tabular-nums text-muted">{time}</span>
              </div>
              <div className="flex items-center gap-2">
                {t("rp.speed")}
                {[0.5, 1, 2, 4].map((s) => <button key={s} onClick={() => setSpeed(s)} aria-pressed={speed === s} className={`min-h-8 rounded-md border px-2 text-xs ${speed === s ? "border-primary bg-primary/15 text-ink" : "border-line text-muted"}`}>{number(s)}×</button>)}
              </div>
              {data && <div className="grid grid-cols-2 gap-2">{teamCard("T",data.t_players)}{teamCard("CT",data.ct_players)}</div>}
              {data && <p className="text-xs text-muted">{t("rp.winner", { w: data.winner || "?" })}</p>}
              {data && data.tickrate > 0 && timeline.length > 0 && (
                <div>
                  <p className="mb-2 text-xs font-semibold text-muted">{t("r3.events")}</p>
                  <ul className="max-h-56 space-y-1 overflow-y-auto pr-1">
                    {timeline.map((event, i) => {
                      const kill = event.kind === "kill" ? event : null;
                      const mine = kill ? kill.attacker === me : event.kind !== "kill" && event.steamid === me;
                      const died = kill?.victim === me;
                      const label = kill
                        ? `${data.names[kill.attacker ?? ""] ?? "—"} → ${data.names[kill.victim] ?? "—"}`
                        : t(event.label);
                      return (
                        <li key={`${event.tick}-${i}`}>
                          <button onClick={() => seek(event.tick)} title={label} className={`flex min-h-8 w-full items-center gap-2 rounded-lg border px-2 py-1 text-left text-xs hover:border-primary ${mine ? "border-primary/60 bg-primary/10" : died ? "border-error/50" : "border-line"}`}>
                            <span className="font-mono text-muted">{secs((event.tick - data.t[0]) / data.tickrate)}</span>
                            <span className="min-w-0 flex-1 truncate">{label}</span>
                            {kill && <span className="text-muted">{kill.weapon}{kill.headshot ? " · HS" : ""}</span>}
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
          {backdrop && <p className="text-xs text-muted">{t("r3.info")}</p>}
          <p className="text-xs text-muted">{radar || backdrop ? t("rp.legendRadar") : t("rp.legend")}</p>
        </div>
      </div>}
    </section>
  );
}
