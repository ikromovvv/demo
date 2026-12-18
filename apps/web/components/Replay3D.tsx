"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Maximize, Minimize, Pause, Play } from "lucide-react";
import { loadReplayGeometry } from "@/lib/replayGeometry";
import { loadRadarAsset, calibratedRadarPlane } from "@/lib/radarCalibration";
import { createPathBackdrop, tacticalFrame } from "@/lib/path-backdrop";
import { getHeatmap, getPositions, type RoundPositions } from "@/lib/api";
import { REPLAY_FOV, createReplayCameraView, replayCameraDistance, replayExtents, replayPlayerSample } from "@/lib/replayCamera";
import { buildReplaySurface, SURFACE_CELL } from "@/lib/replaySurface";
import { bombAt, buildReplayTimeline, clampSeek, replayFrame, sampleAt } from "@/lib/replayTimeline";
import { useI18n, useT } from "@/lib/i18n";
import { replayStorageErrorKey, type ReplayStorageErrorKey } from "@/lib/replayStorage";

/* 3D tactical replay (preview). It draws the same recorded samples as the 2D replay as moving players in 3D space, with height,
   over the calibrated radar picture when the viewer has one locally. It does NOT draw the real map geometry: that needs licensed
   map assets (spec §3: a 3D viewer is not an in-game replay). three.js is imported lazily, only after the user opens this view. */

const SMOKE_R = 144, SMOKE_S = 18;
const COLOR = { T: 0xf59e0b, CT: 0x22d3ee, dead: 0x6b7280 };
const EVENT_KEY = {
  kill: "r3.kill", plant: "r3.plant", defuse: "r3.defuse", explode: "r3.explode",
  smoke: "rp.k.smoke", fire: "rp.k.fire", flash: "rp.k.flash", he: "rp.k.he",
} as const;

function replayClock(tick: number, tickrate: number) {
  const seconds = Math.floor(tick / (tickrate || 64));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function Replay3D({ matchId, rounds, me, initialRound, onRound, cursor }: { cursor?:{current:{round:number;tick:number}|null}; initialRound?:number; onRound?:(round:number)=>void; matchId: string; rounds: number[]; me: string }) {
  const t = useT();
  const { lang } = useI18n();
  const words = (uz: string, ru: string, en: string) => lang === "uz" ? uz : lang === "ru" ? ru : en;
  const section = useRef<HTMLElement>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [cameraMode, setCameraMode] = useState<"follow" | "eye">("follow");
  const [showLabels, setShowLabels] = useState(true);
  const [geometryLoaded, setGeometryLoaded] = useState(false);
  const [showPerformance, setShowPerformance] = useState(false);
  const [performanceStats, setPerformanceStats] = useState<{fps: number; p95: number; samples: number} | null>(null);
  const frameTimes = useRef<{last: number; intervals: number[]}>({last: 0, intervals: []});

  const host = useRef<HTMLDivElement>(null);
  const [round, setRound] = useState(initialRound ?? rounds[0] ?? 1);
  const [data, setData] = useState<RoundPositions | null>(null);
  const [storageError, setStorageError] = useState<ReplayStorageErrorKey>();
  const [error, setError] = useState(false);
  const [cur, setCur] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [follow, setFollow] = useState(""); // steamid to follow, "" = free orbit
  const [fitRevision, setFitRevision] = useState(0);
  const [retry, setRetry] = useState(0);
  const [showSurface, setShowSurface] = useState(true);
  const requestFrame = useRef<(() => void) | null>(null);
  const state = useRef({ cur, follow, showSurface, fitRevision, cameraMode, showLabels, playing, showPerformance, speed });
  const timeline = useMemo(() => data && buildReplayTimeline(data), [data]);
  const order = useMemo(() => (data ? [...data.t_players, ...data.ct_players] : []), [data]);
  const surface = useMemo(() => (data ? buildReplaySurface(data.p) : []), [data]);
  const extents = useMemo(() => data && replayExtents(data.p, data.bounds), [data]);
  const flatSamples = extents?.hasSamples && !extents.hasHeight;

  useEffect(() => {
    const controller = new AbortController();
    setGeometryLoaded(false);
    setData(null); setCur(0); setPlaying(false); setError(false); setStorageError(undefined); setFollow("");
    getPositions(matchId, round, controller.signal).then((positions) => {
      if (controller.signal.aborted) return;
      if (cursor?.current?.round===round) {
        const tl=buildReplayTimeline(positions);
        setCur(clampSeek(cursor.current.tick-tl.start,tl.duration));
      }
      setData(positions);
    }).catch((failure: unknown) => {
      if (controller.signal.aborted) return;
      setStorageError(replayStorageErrorKey(failure));
      setError(true);
    });
    return () => controller.abort();
  }, [matchId, round, retry, cursor]);
  useEffect(()=>{
    if(cursor && timeline && data?.round===round) cursor.current={round,tick:timeline.start+cur};
  },[cursor,data,round,timeline,cur]);

  useEffect(() => {
    const sync = () => setFullscreen(document.fullscreenElement === section.current);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  useEffect(() => {
    if (!expanded) return;
    const key = (event: KeyboardEvent) => { if (event.key === "Escape") setExpanded(false); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [expanded]);

  async function toggleFullscreen() {
    if (expanded) { setExpanded(false); return; }
    if (document.fullscreenElement === section.current) { await document.exitFullscreen(); return; }
    if (!document.fullscreenEnabled || !section.current?.requestFullscreen) { setExpanded(true); return; }
    try { await section.current.requestFullscreen(); }
    catch { setExpanded(true); }
  }

  useEffect(() => {
    frameTimes.current = {last: 0, intervals: []};
    setPerformanceStats(null);
  }, [round, showPerformance, speed]);

  const total = timeline?.duration ?? 0;
  const clock = `${replayClock(cur, data?.tickrate ?? 64)} / ${replayClock(total, data?.tickrate ?? 64)}`;
  const eventTicks = useMemo(() => {
    const ticks = new Map<number, boolean>();
    if (timeline && total > 0) {
      for (const marker of timeline.markers) {
        const percent = Math.round(100 * clampSeek(marker.tick - timeline.start, total) / total);
        ticks.set(percent, marker.kind === "kill" || ticks.get(percent) === true);
      }
    }
    return [...ticks];
  }, [timeline, total]);
  useEffect(() => {
    state.current = { cur, follow, showSurface, fitRevision, cameraMode, showLabels, playing, showPerformance, speed };
    requestFrame.current?.();
  }, [cur, follow, showSurface, fitRevision, cameraMode, showLabels, playing, showPerformance, speed]);

  useEffect(() => {
    const el = host.current;
    if (!el || !data || !timeline || !extents) return;
    const controller = new AbortController();
    let raf = 0, cleanup = () => {};
    const fail = () => {
      if (controller.signal.aborted) return;
      controller.abort();
      cleanup();
      setPlaying(false);
      setError(true);
    };
    (async () => {
      const THREE = await import("three");
      const { OrbitControls } = await import("three/examples/jsm/controls/OrbitControls.js");
      if (controller.signal.aborted) return;
      const W = el.clientWidth || 640;
      const heightFor = (width: number) => (document.fullscreenElement === section.current || el.closest("[data-expanded=true]"))
        ? Math.max(280, Math.min(window.innerHeight * 0.72, width * 0.72))
        : Math.min(660, Math.max(360, Math.round(width * .6)));
      let H = heightFor(W);
      const renderer = new THREE.WebGLRenderer({ antialias: true });
      const scene = new THREE.Scene();
      let controls: InstanceType<typeof OrbitControls> | undefined;
      let observer: ResizeObserver | undefined;
      let resize: (() => void) | undefined;
      cleanup = () => {
        cancelAnimationFrame(raf);
        requestFrame.current = null;
        observer?.disconnect();
        if (resize) document.removeEventListener("fullscreenchange", resize);
        controls?.dispose();
        renderer.domElement.removeEventListener("webglcontextlost", fail);
        scene.traverse((object) => {
          const item = object as InstanceType<typeof THREE.Mesh>;
          if (item instanceof THREE.InstancedMesh) item.dispose();
          if (!(object instanceof THREE.Sprite)) item.geometry?.dispose();
          const materials = Array.isArray(item.material) ? item.material : [item.material];
          for (const material of materials) {
            const m = material as (InstanceType<typeof THREE.Material> & { map?: { dispose(): void } | null }) | undefined;
            m?.map?.dispose();
            m?.dispose();
          }
        });
        renderer.dispose();
        renderer.forceContextLoss();
        renderer.domElement.remove();
        cleanup = () => {};
      };
      renderer.domElement.addEventListener("webglcontextlost", fail);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.setSize(W, H);
      el.appendChild(renderer.domElement);
      scene.background = new THREE.Color(0x0b1020);
      scene.add(new THREE.AmbientLight(0xffffff, 0.9));
      const sun = new THREE.DirectionalLight(0xffffff, 0.6); sun.position.set(-1, 2, 1); scene.add(sun);
      const camera = new THREE.PerspectiveCamera(REPLAY_FOV, W / H, 5, 30000);

      // World (x east, y north, z up) -> three (x east, y up, -z north).
      const { x: cx, y: cy, z: cz, span, floor, radius } = extents;
      const V = (x: number, y: number, z: number) => new THREE.Vector3(x, z, -y);
      const grid = new THREE.GridHelper(span * 1.4, 28, 0x2a3558, 0x1a2340);
      grid.position.copy(V(cx, cy, floor - 1));
      scene.add(grid);

      const heights = new THREE.InstancedMesh(
        new THREE.BoxGeometry(SURFACE_CELL * .88, 4, SURFACE_CELL * .88),
        new THREE.MeshLambertMaterial({ color: 0x4f7397, transparent: true, opacity: .18, depthWrite: false }),
        surface.length,
      );
      const matrix = new THREE.Matrix4();
      surface.forEach(({ x, y, z }, index) => heights.setMatrixAt(index, matrix.makeTranslation(x, z - 3, -y)));
      heights.instanceMatrix.needsUpdate = true;
      scene.add(heights);

      void (async () => {
        try {
          const mesh = await loadReplayGeometry(data.map, controller.signal);
          if (mesh && !controller.signal.aborted) {
            const { GLTFLoader } = await import("three/examples/jsm/loaders/GLTFLoader.js");
            if (controller.signal.aborted) return;
            const gltf = await new GLTFLoader().parseAsync(mesh.data, "");
            if (controller.signal.aborted) {
              gltf.scene.traverse((object) => {
                if (!(object instanceof THREE.Mesh)) return;
                object.geometry.dispose();
                for (const material of Array.isArray(object.material) ? object.material : [object.material]) material.dispose();
              });
              return;
            }
            gltf.scene.position.copy(V(...mesh.config.origin));
            gltf.scene.scale.setScalar(mesh.config.unitsPerMeter);
            scene.add(gltf.scene);
            grid.visible = false;
            setGeometryLoaded(true);
            requestFrame.current?.();
            return;
          }
        } catch { /* Fall back to the tactical view if an optional mesh fails. */ }
        if (controller.signal.aborted) return;
        try {
          const asset = await loadRadarAsset(data.map, controller.signal);
          if (controller.signal.aborted) return;
          if (!asset) throw new Error("Radar unavailable");
          const { x, y, side } = calibratedRadarPlane(asset.cfg);
          const tex = new THREE.Texture(asset.img);
          tex.needsUpdate = true;
          tex.colorSpace = THREE.SRGBColorSpace;
          const plane = new THREE.Mesh(new THREE.PlaneGeometry(side, side), new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.85 }));
          plane.rotation.x = -Math.PI / 2;
          plane.position.copy(V(x, y, floor - 2));
          scene.add(plane);
          grid.visible = false;
          requestFrame.current?.();
        } catch {
          if (controller.signal.aborted) return;
          const heat = await getHeatmap(matchId,"","all",controller.signal).catch(()=>null);
          if (!heat || controller.signal.aborted) return;
          const frame = tacticalFrame(heat.bounds,1280);
          const canvas = createPathBackdrop(heat,frame.project,1280);
          if (!canvas) return;
          const tex = new THREE.CanvasTexture(canvas);
          tex.colorSpace = THREE.SRGBColorSpace;
          tex.anisotropy = Math.min(8,renderer.capabilities.getMaxAnisotropy());
          const plane = new THREE.Mesh(new THREE.PlaneGeometry(frame.side,frame.side), new THREE.MeshBasicMaterial({map:tex}));
          plane.rotation.x = -Math.PI/2;
          plane.position.copy(V(frame.x,frame.y,floor-2));
          scene.add(plane);
          grid.visible=false;
          requestFrame.current?.();
        }
      })();

      const labelHeight = 27;
      const labelWidth = 108;
      const labelScale = 2 * Math.tan(REPLAY_FOV * Math.PI / 360) / H;
      const label = (text: string) => {
        const c = document.createElement("canvas"); c.width = 256; c.height = 64;
        const g = c.getContext("2d")!; g.font = "bold 30px sans-serif"; g.fillStyle = "#fff"; g.strokeStyle = "#0b1020"; g.lineWidth = 6; g.textAlign = "center";
        g.strokeText(text, 128, 42, 244); g.fillText(text, 128, 42, 244);
        const s = new THREE.Sprite(new THREE.SpriteMaterial({
          map: new THREE.CanvasTexture(c), depthTest: false, sizeAttenuation: false,
        }));
        s.scale.set(labelWidth * labelScale, labelHeight * labelScale, 1);
        s.center.set(.5, 0);
        s.position.y = 100;
        s.renderOrder = 10;
        return s;
      };
      const people = new Map<string, {
        g: InstanceType<typeof THREE.Group>;
        body: InstanceType<typeof THREE.Mesh>;
        name: InstanceType<typeof THREE.Sprite>;
        side: "T" | "CT";
      }>();
      const labelOrder = order.includes(me) ? [me, ...order.filter((id) => id !== me)] : order;
      for (const sid of labelOrder) {
        const side = data.t_players.includes(sid) ? "T" : "CT";
        const g = new THREE.Group();
        const body = new THREE.Mesh(new THREE.CylinderGeometry(15, 15, 64, 14), new THREE.MeshLambertMaterial({ color: COLOR[side] }));
        body.position.y = 32; g.add(body);
        const nose = new THREE.Mesh(new THREE.ConeGeometry(9, 34, 10), new THREE.MeshLambertMaterial({ color: 0xffffff }));
        nose.rotation.z = -Math.PI / 2; nose.position.set(26, 52, 0); g.add(nose); // points along local +x = facing direction
        const name = label((data.names[sid] ?? "?").slice(0, 12));
        g.add(name);
        if (sid === me) { const ring = new THREE.Mesh(new THREE.RingGeometry(24, 30, 28), new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide })); ring.rotation.x = -Math.PI / 2; ring.position.y = 1; g.add(ring); }
        scene.add(g); people.set(sid, { g, body, name, side });
      }
      const smokes = (data.events ?? []).filter((e) => e.kind === "smoke").map((e) => {
        const m = new THREE.Mesh(new THREE.SphereGeometry(SMOKE_R, 20, 14), new THREE.MeshBasicMaterial({ color: 0xcbd5e1, transparent: true, opacity: 0.35, depthWrite: false }));
        m.visible = false; scene.add(m);
        return { e, m };
      });
      const bomb = new THREE.Mesh(new THREE.BoxGeometry(24, 12, 16), new THREE.MeshLambertMaterial({ color: 0xef4444 }));
      bomb.visible = false; scene.add(bomb);

      const orbit = new OrbitControls(camera, renderer.domElement);
      controls = orbit;
      orbit.maxPolarAngle = Math.PI / 2 - 0.02;
      orbit.listenToKeyEvents(el);
      const center = V(cx, cy, cz);
      const home = new THREE.Vector3();
      const nextHome = new THREE.Vector3();
      const homeDirection = new THREE.Vector3(0, 1, .65).normalize();
      const calculateHome = () => {
        const distance = replayCameraDistance(radius, camera.aspect) * .88;
        nextHome.copy(center).addScaledVector(homeDirection, distance);
        camera.far = Math.max(30000, distance + radius * 3);
        camera.updateProjectionMatrix();
      };
      calculateHome();
      home.copy(nextHome);
      const cameraView = createReplayCameraView(camera.position, orbit.target, center, home, () => orbit.update());
      cameraView.fit();
      const dir = new THREE.Vector3();
      const eye = new THREE.Vector3();
      const screen = new THREE.Vector3();
      let viewportWidth = W;
      let fittedRevision = state.current.fitRevision;
      let lastFrame = 0;
      let lastClockUpdate = 0;
      let playbackTick = 0;

      const frame = (now: number) => {
        raf = 0;
        if (controller.signal.aborted) return;
        try {
          const { cur, follow, showSurface, fitRevision, cameraMode, showLabels, playing, showPerformance, speed } = state.current;
          if (fittedRevision !== fitRevision) {
            fittedRevision = fitRevision;
            cameraView.fit();
          }
          heights.visible = showSurface;
          if (playing) {
            if (!lastFrame) {
              playbackTick = cur;
              lastClockUpdate = now;
            } else {
              playbackTick = clampSeek(playbackTick + (now - lastFrame) * data.tickrate * speed / 1000, timeline.duration);
            }
            lastFrame = now;
            if (now - lastClockUpdate >= 65 || playbackTick === timeline.duration) {
              lastClockUpdate = now;
              setCur(playbackTick);
            }
            if (playbackTick === timeline.duration) setPlaying(false);
          } else {
            lastFrame = 0;
            playbackTick = cur;
          }
          const tickNow = timeline.start + playbackTick;
          const firstSample = data.t[0];
          const lastSample = data.t.at(-1);
          const sampleFrame = firstSample !== undefined && lastSample !== undefined
            && tickNow >= firstSample && tickNow <= lastSample
            ? replayFrame(data.t, tickNow - firstSample)
            : null;
          let followed: number[] | null = null;
          for (const [sid, player] of people) {
            const sample = sampleAt(data.p[sid] ?? [], sampleFrame);
            if (!replayPlayerSample(sample)) {
              player.g.visible = false;
              continue;
            }
            player.g.visible = true;
            const dead = sample[3] <= 0;
            player.g.position.set(sample[0], Number.isFinite(sample[4]) ? sample[4] : floor + 8, -sample[1]);
            player.g.rotation.y = sample[2] * Math.PI / 180;
            player.body.rotation.z = dead ? Math.PI / 2 : 0;
            player.body.position.y = dead ? 12 : 32;
            (player.body.material as InstanceType<typeof THREE.MeshLambertMaterial>).color.setHex(dead ? COLOR.dead : COLOR[player.side]);
            if (sid === follow && !dead) {
              followed = sample;
              if (cameraMode === "eye") player.g.visible = false;
            }
          }
          for (const smoke of smokes) {
            const { e, m } = smoke;
            m.visible = tickNow >= e.tick && tickNow <= (e.end ?? e.tick + SMOKE_S * data.tickrate);
            if (m.visible) m.position.set(e.x, floor + SMOKE_R * 0.6, -e.y);
          }

          const plant = bombAt(timeline.bombPhases, tickNow);
          bomb.visible = !!plant;
          if (plant) bomb.position.set(plant.x, floor + 8, -plant.y);
          orbit.enabled = !followed;
          cameraView.follow(!!followed);
          if (followed) {
            const yaw = followed[2] * Math.PI / 180;
            dir.set(Math.cos(yaw), 0, -Math.sin(yaw));
            eye.set(followed[0], Number.isFinite(followed[4]) ? followed[4] : floor + 8, -followed[1]);
            // Demos currently give yaw and feet height, so use a level eye-line.
            const firstPerson = cameraMode === "eye";
            camera.position.copy(eye).addScaledVector(dir, firstPerson ? 0 : -230);
            camera.position.y += firstPerson ? 64 : 150;
            if (firstPerson && Number.isFinite(followed[5])) {
              const pitch = followed[5] * Math.PI / 180;
              dir.multiplyScalar(Math.cos(pitch));
              dir.y = -Math.sin(pitch);
            }
            orbit.target.copy(eye).addScaledVector(dir, 220);
            orbit.target.y += firstPerson ? 64 : 40;
            camera.lookAt(orbit.target);
          }
          // Keep labels readable in CSS pixels and give the current player's label priority.
          // Use the bottom anchor so the label stays above the player model at a distance.
          camera.updateMatrixWorld();
          const occupied: { x: number; y: number }[] = [];
          for (const player of people.values()) {
            if (!player.g.visible) continue;
            player.name.getWorldPosition(screen).project(camera);
            const anchor = (screen.x + 1) * viewportWidth / 2;
            const x = Math.max(labelWidth / 2, Math.min(viewportWidth - labelWidth / 2, anchor));
            player.name.center.x = .5 + (anchor - x) / labelWidth;
            const y = (1 - screen.y) * H / 2;
            player.name.visible = showLabels && screen.z >= -1 && screen.z <= 1
              && anchor >= 0 && anchor <= viewportWidth
              && y >= labelHeight && y <= H
              && !occupied.some((p) => Math.abs(p.x - x) < labelWidth && Math.abs(p.y - y) < labelHeight);
            if (player.name.visible) occupied.push({ x, y });
          }
          renderer.render(scene, camera);
          const measurement = frameTimes.current;
          if (playing && showPerformance && !document.hidden) {
            const elapsed = now - measurement.last;
            if (measurement.last && elapsed > 0 && elapsed <= 1000) measurement.intervals.push(elapsed);
            measurement.last = now;
            if (measurement.intervals.length >= 120) {
              const intervals = measurement.intervals.sort((a, b) => a - b);
              const average = intervals.reduce((sum, value) => sum + value, 0) / intervals.length;
              setPerformanceStats({
                fps: Math.round(1000 / average),
                p95: Math.round(intervals[Math.ceil(intervals.length * .95) - 1] * 10) / 10,
                samples: intervals.length,
              });
              measurement.intervals = [];
            }
          } else {
            measurement.last = 0;
            measurement.intervals = [];
          }
          if (playing && playbackTick < timeline.duration) schedule();
        } catch {
          fail();
        }
      };
      const schedule = () => {
        if (!raf && !controller.signal.aborted) raf = requestAnimationFrame(frame);
      };
      requestFrame.current = schedule;
      orbit.addEventListener("change", schedule);
      resize = () => {
        if (controller.signal.aborted) return;
        const width = el.clientWidth || W;
        viewportWidth = width;
        H = heightFor(width);
        const scale = 2 * Math.tan(REPLAY_FOV * Math.PI / 360) / H;
        for (const player of people.values()) player.name.scale.set(labelWidth*scale,labelHeight*scale,1);
        renderer.setSize(width, H);
        camera.aspect = width / H;
        calculateHome();
        cameraView.resize(nextHome);
        schedule();
      };
      observer = new ResizeObserver(resize);
      observer.observe(el);
      document.addEventListener("fullscreenchange", resize);
      schedule();
    })().catch(fail);
    return () => { controller.abort(); cleanup(); };
  }, [matchId, data, order, me, surface, timeline, extents]);

  return (
    <section ref={section} data-expanded={expanded} aria-labelledby="r3"
      className={`card overflow-auto p-3 sm:p-5 ${expanded ? "fixed inset-0 z-50 rounded-none" : ""}`}>
      <h2 id="r3" className="font-semibold">{t("r3.title")} <span className="ml-1 rounded bg-warning/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-warning">{t("r3.preview")}</span></h2>
      {(surface.length > 0 || flatSamples) && (
        <p className="mb-3 text-xs text-muted">{geometryLoaded
          ? words("Kalibrlangan 3D geometriya", "Калиброванная 3D-геометрия", "Calibrated 3D geometry")
          : t(surface.length ? "r3.info" : "r3.flat")}</p>
      )}
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <label>{t("rp.round")} <select value={round} onChange={(e) => {setRound(Number(e.target.value)); onRound?.(Number(e.target.value));}} className="rounded-lg border border-line bg-surface px-2 py-1">
          {rounds.map((n) => <option key={n} value={n}>{n}</option>)}</select></label>
        <label>{t("r3.follow")} <select value={follow} onChange={(e) => setFollow(e.target.value)} className="rounded-lg border border-line bg-surface px-2 py-1">
          <option value="">{t("r3.free")}</option>
          {order.map((sid) => <option key={sid} value={sid}>{data?.names[sid] ?? sid}</option>)}</select></label>
        <label>{t("rp.speed")} <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="rounded-lg border border-line bg-surface px-2 py-1">
          {[0.25, 0.5, 1, 2, 4].map((s) => <option key={s} value={s}>×{s}</option>)}</select></label>
        {follow && <label>{words("Kamera", "Камера", "Camera")}
          <select value={cameraMode} onChange={(e) => setCameraMode(e.target.value === "eye" ? "eye" : "follow")}>
            <option value="follow">{words("Kuzatuv", "Наблюдение", "Follow")}</option>
            <option value="eye">{words("O‘yinchi ko‘zi · taxminiy", "От первого лица · приближённо", "Eye level · approximate")}</option>
          </select>
        </label>}
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={showLabels} onChange={(e) => setShowLabels(e.target.checked)} />
          {words("Ismlar", "Имена", "Player names")}
        </label>
        {(
          <button type="button" onClick={toggleFullscreen} disabled={!data || error}
            className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line px-3 disabled:opacity-50">
            {(fullscreen || expanded) ? <Minimize size={16} /> : <Maximize size={16} />}
            {(fullscreen || expanded) ? words("Ekrandan chiqish", "Свернуть", "Exit fullscreen") : words("To‘liq ekran", "На весь экран", "Fullscreen")}
          </button>
        )}
        <button type="button" disabled={!data || error} className="rounded-lg border border-line px-2 py-1 disabled:opacity-50"
          onClick={() => { setFollow(""); setFitRevision((revision) => revision + 1); }}>
          {t("r3.fit")}
        </button>
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={showPerformance}
            onChange={(event) => setShowPerformance(event.target.checked)} />
          {words("Kadr tezligi", "Частота кадров", "Frame rate")}
        </label>
        {showPerformance && <output className="font-mono text-xs tabular-nums text-muted">
          {performanceStats ? `${performanceStats.fps} FPS · p95 ${performanceStats.p95} ms · ${performanceStats.samples} ${words("kadr", "кадров", "frames")}`
            : words("Ijro vaqtida o‘lchanadi", "Измеряется при воспроизведении", "Measured during playback")}
        </output>}
      </div>
      {surface.length > 0 && <label className="mb-3 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={showSurface} onChange={(e) => setShowSurface(e.target.checked)} />
        {t("r3.surface")}
      </label>}
      {error && <div role="status" className="mb-3 flex items-center gap-3 text-sm text-muted">
        <p>{t(storageError ?? "r3.missing")}</p>
        <button type="button" className="rounded border border-line px-2 py-1" onClick={() => setRetry((n) => n + 1)}>
          {t("r3.retry")}
        </button>
      </div>}
      <div ref={host} hidden={error} tabIndex={data && !error && !follow ? 0 : undefined} role="group"
        aria-label={t("r3.title")} aria-describedby="r3-camera-help"
        className="w-full overflow-hidden rounded-xl border border-line focus-visible:ring-2 focus-visible:ring-primary" style={{ minHeight: 360 }} />
      {!data && !error && <p className="mt-2 text-sm text-muted" aria-live="polite">{t("mp.loading")}</p>}
      <div className="mt-3 flex items-center gap-3">
        <button onClick={() => { if (cur >= total) setCur(0); setPlaying((p) => !p); }} disabled={!total || error} aria-label={t(playing ? "rp.pause" : "rp.play")}
          className="grid size-9 place-items-center rounded-full bg-primary text-white disabled:opacity-50">{playing ? <Pause size={16} /> : <Play size={16} />}</button>
        <div className="min-w-0 flex-1">
          <input type="range" min={0} max={Math.max(total, 1)} value={cur}
            onChange={(e) => { setPlaying(false); setCur(Number(e.target.value)); }}
            disabled={!total || error} aria-label={t("rp.seek")} aria-valuetext={clock} className="block w-full accent-primary" />
          {eventTicks.length > 0 && <div aria-hidden="true" className="relative mx-2 mt-1 h-1">
            {eventTicks.map(([percent, kill]) => (
              <span key={percent} style={{ left: `${percent}%` }}
                className={`absolute h-1 w-px ${kill ? "bg-rose-400/70" : "bg-cyan/60"}`} />
            ))}
          </div>}
        </div>
        <span aria-hidden="true" className="shrink-0 font-mono text-xs text-muted">{clock}</span>
      </div>
      {timeline && timeline.markers.length > 0 && <details className="mt-3">
        <summary className="cursor-pointer text-sm">{t("r3.events")}</summary>
        <ul className="mt-2 flex max-h-44 flex-wrap gap-1 overflow-auto">
          {timeline.markers.map((marker, index) => {
            const offset = clampSeek(marker.tick - timeline.start, total);
            const seconds = Math.max(0, marker.tick - timeline.start) / (data?.tickrate || 64);
            const victim = marker.kind === "kill" ? marker.kill.victim : undefined;
            return <li key={index}>
              <button type="button" disabled={!total || error} className="rounded border border-line px-2 py-1 text-xs disabled:opacity-50"
                onClick={() => { setPlaying(false); setCur(offset); }}>
                {seconds.toFixed(1)}s · {t(EVENT_KEY[marker.kind])}{victim && ` · ${data?.names[victim] ?? victim}`}
              </button>
            </li>;
          })}
        </ul>
      </details>}
      <p id="r3-camera-help" className="mt-2 text-xs text-muted">{t("r3.hint")}</p>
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
