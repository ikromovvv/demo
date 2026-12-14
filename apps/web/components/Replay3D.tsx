"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { getPositions, type RoundPositions } from "@/lib/api";
import { useT } from "@/lib/i18n";

/* 3D tactical replay (preview). It draws the same recorded samples as the 2D replay as moving players in 3D space, with height,
   over the calibrated radar picture when the viewer has one locally. It does NOT draw the real map geometry: that needs licensed
   map assets (spec §3: a 3D viewer is not an in-game replay). three.js is imported lazily, only after the user opens this view. */

interface Radar { image: string; pos_x: number; pos_y: number; scale: number; size?: number }
type Sample = number[] | null; // x, y, yaw, hp, z?
const SMOKE_R = 144, SMOKE_S = 18;
const COLOR = { T: 0xf59e0b, CT: 0x22d3ee, dead: 0x6b7280 };

function lerpSample(arr: Sample[], i: number, f: number): number[] | null {
  const a = arr[i], b = arr[i + 1];
  if (a && b) return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2], f < 0.5 ? a[3] : b[3], (a[4] ?? 0) + ((b[4] ?? a[4] ?? 0) - (a[4] ?? 0)) * f];
  return a ?? b ?? null;
}

export function Replay3D({ matchId, rounds, me }: { matchId: string; rounds: number[]; me: string }) {
  const t = useT();
  const host = useRef<HTMLDivElement>(null);
  const [round, setRound] = useState(rounds[0] ?? 1);
  const [data, setData] = useState<RoundPositions | null>(null);
  const [error, setError] = useState(false);
  const [cur, setCur] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(2);
  const [follow, setFollow] = useState(""); // steamid to follow, "" = free orbit
  const state = useRef({ data: null as RoundPositions | null, cur: 0, follow: "" });
  state.current.data = data; state.current.cur = cur; state.current.follow = follow;

  useEffect(() => {
    setData(null); setCur(0); setPlaying(false); setError(false);
    getPositions(matchId, round).then(setData).catch(() => setError(true));
  }, [matchId, round]);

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

  const order = useMemo(() => (data ? [...data.t_players, ...data.ct_players] : []), [data]);
  const hasHeight = useMemo(() => !!data && Object.values(data.p).some((a) => a.some((s) => s && s.length > 4)), [data]);

  // Scene: built once per loaded round; the render loop reads the latest time from `state`.
  useEffect(() => {
    const el = host.current;
    if (!el || !data) return;
    let disposed = false, raf = 0, cleanup = () => {};
    (async () => {
      const THREE = await import("three");
      const { OrbitControls } = await import("three/examples/jsm/controls/OrbitControls.js");
      if (disposed) return;
      const W = el.clientWidth || 640, H = 420;
      const renderer = new THREE.WebGLRenderer({ antialias: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.setSize(W, H);
      el.appendChild(renderer.domElement);
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0x0b1020);
      scene.add(new THREE.AmbientLight(0xffffff, 0.9));
      const sun = new THREE.DirectionalLight(0xffffff, 0.6); sun.position.set(-1, 2, 1); scene.add(sun);
      const camera = new THREE.PerspectiveCamera(55, W / H, 5, 30000);

      // World (x east, y north, z up) -> three (x east, y up, -z north).
      const all = Object.values(data.p).flat().filter(Boolean) as number[][];
      const xs = all.map((s) => s[0]), ys = all.map((s) => s[1]), zs = all.map((s) => s[4] ?? 0);
      const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), 800);
      const floor = zs.length ? Math.min(...zs) - 8 : 0;
      const V = (x: number, y: number, z: number) => new THREE.Vector3(x, z, -y);

      // Ground: radar picture if this install has one, otherwise a grid.
      const grid = new THREE.GridHelper(span * 1.4, 28, 0x2a3558, 0x1a2340); grid.position.copy(V(cx, cy, floor - 1)); scene.add(grid);
      try {
        const m: Record<string, Radar> = await fetch("/radars/manifest.json").then((r) => r.json());
        const cfg = m[data.map];
        if (cfg?.image && !disposed) {
          const tex = await new THREE.TextureLoader().loadAsync(`/radars/${cfg.image}`);
          tex.colorSpace = THREE.SRGBColorSpace;
          const side = (cfg.size ?? 1024) * cfg.scale;
          const plane = new THREE.Mesh(new THREE.PlaneGeometry(side, side), new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.85 }));
          plane.rotation.x = -Math.PI / 2;
          plane.position.copy(V(cfg.pos_x + side / 2, cfg.pos_y - side / 2, floor - 2));
          scene.add(plane);
          scene.remove(grid);
        }
      } catch { /* no radar locally: the grid stays */ }

      const label = (text: string) => {
        const c = document.createElement("canvas"); c.width = 256; c.height = 64;
        const g = c.getContext("2d")!; g.font = "bold 30px sans-serif"; g.fillStyle = "#fff"; g.strokeStyle = "#0b1020"; g.lineWidth = 6; g.textAlign = "center";
        g.strokeText(text, 128, 42); g.fillText(text, 128, 42);
        const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
        s.scale.set(120, 30, 1); s.position.y = 100; s.renderOrder = 10;
        return s;
      };
      const people = new Map<string, { g: InstanceType<typeof THREE.Group>; body: InstanceType<typeof THREE.Mesh>; side: "T" | "CT" }>();
      for (const sid of order) {
        const side = data.t_players.includes(sid) ? "T" : "CT";
        const g = new THREE.Group();
        const body = new THREE.Mesh(new THREE.CylinderGeometry(15, 15, 64, 14), new THREE.MeshLambertMaterial({ color: COLOR[side] }));
        body.position.y = 32; g.add(body);
        const nose = new THREE.Mesh(new THREE.ConeGeometry(9, 34, 10), new THREE.MeshLambertMaterial({ color: 0xffffff }));
        nose.rotation.z = -Math.PI / 2; nose.position.set(26, 52, 0); g.add(nose); // points along local +x = facing direction
        g.add(label((data.names[sid] ?? "?").slice(0, 12)));
        if (sid === me) { const ring = new THREE.Mesh(new THREE.RingGeometry(24, 30, 28), new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide })); ring.rotation.x = -Math.PI / 2; ring.position.y = 1; g.add(ring); }
        scene.add(g); people.set(sid, { g, body, side });
      }
      const smokes = (data.events ?? []).filter((e) => e.kind === "smoke").map((e) => {
        const m = new THREE.Mesh(new THREE.SphereGeometry(SMOKE_R, 20, 14), new THREE.MeshBasicMaterial({ color: 0xcbd5e1, transparent: true, opacity: 0.35, depthWrite: false }));
        m.visible = false; scene.add(m);
        return { e, m, z: floor };
      });
      const plant = (data.events ?? []).find((e) => e.kind === "plant");
      const bomb = new THREE.Mesh(new THREE.BoxGeometry(24, 12, 16), new THREE.MeshLambertMaterial({ color: 0xef4444 }));
      bomb.visible = false; scene.add(bomb);

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.maxPolarAngle = Math.PI / 2 - 0.02;
      const start = V(cx, cy - span * 0.55, floor + span * 0.55);
      camera.position.copy(start); controls.target.copy(V(cx, cy, floor)); controls.update();

      const resize = () => { const w = el.clientWidth || W; renderer.setSize(w, H); camera.aspect = w / H; camera.updateProjectionMatrix(); };
      window.addEventListener("resize", resize);
      const lastPos = new Map<string, number[]>();

      const frame = () => {
        raf = requestAnimationFrame(frame);
        const d = state.current.data, c = state.current.cur;
        if (!d) return;
        const idx = Math.min(d.t.length - 2, Math.max(0, Math.floor(c / d.step)));
        const f = Math.min(1, Math.max(0, (c - idx * d.step) / d.step));
        const tickNow = d.t[0] + c;
        for (const [sid, o] of people) {
          const s = lerpSample(d.p[sid] ?? [], idx, f);
          if (!s) { o.g.visible = false; continue; }
          o.g.visible = true;
          const dead = s[3] <= 0;
          o.g.position.copy(V(s[0], s[1], s[4] ?? floor + 8));
          o.g.rotation.y = (s[2] * Math.PI) / 180;
          o.body.rotation.z = dead ? Math.PI / 2 : 0; o.body.position.y = dead ? 12 : 32;
          (o.body.material as InstanceType<typeof THREE.MeshLambertMaterial>).color.setHex(dead ? COLOR.dead : COLOR[o.side]);
          lastPos.set(sid, s);
        }
        for (const sm of smokes) {
          const on = tickNow >= sm.e.tick && tickNow <= (sm.e.end ?? sm.e.tick + SMOKE_S * d.tickrate);
          sm.m.visible = on;
          if (on) sm.m.position.copy(V(sm.e.x, sm.e.y, floor + SMOKE_R * 0.6));
        }
        bomb.visible = !!plant && tickNow >= plant.tick;
        if (plant) bomb.position.copy(V(plant.x, plant.y, floor + 8));
        const fs = state.current.follow && lastPos.get(state.current.follow);
        if (fs) {
          const yaw = (fs[2] * Math.PI) / 180, p = V(fs[0], fs[1], fs[4] ?? floor + 8);
          const dir = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
          camera.position.copy(p).addScaledVector(dir, -230).add(new THREE.Vector3(0, 150, 0));
          camera.lookAt(p.clone().addScaledVector(dir, 220).add(new THREE.Vector3(0, 40, 0)));
          controls.target.copy(p);
        } else controls.update();
        renderer.render(scene, camera);
      };
      frame();

      cleanup = () => {
        cancelAnimationFrame(raf);
        window.removeEventListener("resize", resize);
        controls.dispose();
        scene.traverse((o) => {
          const m = o as InstanceType<typeof THREE.Mesh>;
          m.geometry?.dispose?.();
          const mat = m.material as InstanceType<typeof THREE.Material> & { map?: { dispose(): void } | null } | undefined;
          if (mat) { mat.map?.dispose?.(); mat.dispose?.(); }
        });
        renderer.dispose();
        renderer.domElement.remove();
      };
    })().catch(() => setError(true));
    return () => { disposed = true; cancelAnimationFrame(raf); cleanup(); };
  }, [data, order, me]);

  if (error) return <p className="card p-5 text-sm text-muted">{t("r3.missing")}</p>;
  return (
    <section aria-labelledby="r3" className="card p-5">
      <h2 id="r3" className="font-semibold">{t("r3.title")} <span className="ml-1 rounded bg-warning/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-warning">{t("r3.preview")}</span></h2>
      <p className="mb-3 text-xs text-muted">{t(hasHeight ? "r3.lead" : "r3.flat")}</p>
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <label>{t("rp.round")} <select value={round} onChange={(e) => setRound(Number(e.target.value))} className="rounded-lg border border-line bg-surface px-2 py-1">
          {rounds.map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
        <label>{t("r3.follow")} <select value={follow} onChange={(e) => setFollow(e.target.value)} className="rounded-lg border border-line bg-surface px-2 py-1">
          <option value="">{t("r3.free")}</option>
          {order.map((sid) => <option key={sid} value={sid}>{data?.names[sid] ?? sid}</option>)}</select></label>
        <label>{t("rp.speed")} <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="rounded-lg border border-line bg-surface px-2 py-1">
          {[0.5, 1, 2, 4].map((s) => <option key={s} value={s}>×{s}</option>)}</select></label>
      </div>
      <div ref={host} className="w-full overflow-hidden rounded-xl border border-line" style={{ minHeight: 420 }} aria-label={t("r3.title")} />
      {!data && <p className="mt-2 text-sm text-muted" aria-live="polite">{t("mp.loading")}</p>}
      <div className="mt-3 flex items-center gap-3">
        <button onClick={() => { if (cur >= total) setCur(0); setPlaying((p) => !p); }} disabled={!data} aria-label={t(playing ? "rp.pause" : "rp.play")}
          className="grid size-9 place-items-center rounded-full bg-primary text-white disabled:opacity-50">{playing ? <Pause size={16} /> : <Play size={16} />}</button>
        <input type="range" min={0} max={Math.max(total, 1)} value={cur} onChange={(e) => { setPlaying(false); setCur(Number(e.target.value)); }} disabled={!data} aria-label={t("rp.seek")} className="flex-1 accent-primary" />
      </div>
      <p className="mt-2 text-xs text-muted">{t("r3.hint")}</p>
    </section>
  );
}

/** Heavy part stays out of the page until asked for. */
export function Replay3DLauncher(props: { matchId: string; rounds: number[]; me: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  if (open) return <Replay3D {...props} />;
  return (
    <section className="card flex flex-wrap items-center justify-between gap-3 p-5">
      <div><h2 className="font-semibold">{t("r3.title")}</h2><p className="text-xs text-muted">{t("r3.launch")}</p></div>
      <button onClick={() => setOpen(true)} className="rounded-lg border border-primary px-3 py-1.5 text-sm font-semibold text-primary">{t("r3.open")}</button>
    </section>
  );
}
