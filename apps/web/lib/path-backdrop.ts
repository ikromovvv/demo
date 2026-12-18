import type { Heatmap } from "./api";

// A square, north-up canvas and its matching plane in world coordinates.
export function tacticalFrame([west,south,east,north]: Heatmap["bounds"], size: number) {
  const side = Math.max(east-west,north-south,1) / 0.91;
  const x = (east+west)/2, y = (north+south)/2;
  const project = (wx:number,wy:number): [number,number] =>
    [size*(0.5+(wx-x)/side),size*(0.5-(wy-y)/side)];
  return {side,x,y,project};
}

// Approximate orientation labels only. No floor plan or game artwork is bundled.
const landmarks: Record<string,[string,number,number][]> = {
  dust2:[["A",1240,2530],["B",-1650,2530],["MID",-340,1060],["LONG",1470,1360],["CT",240,2210],["T",-530,-700],["SHORT",450,1590],["TUNNELS",-1850,1140]],
  mirage:[["A",-350,-2130],["B",-1970,620],["MID",-650,-430]],
  inferno:[["A",2040,330],["B",480,2800]],
};
type Project = (x: number, y: number) => readonly [number, number];
type Tile = {
  left: number; top: number; right: number; bottom: number;
  north: boolean; east: boolean; south: boolean; west: boolean;
  density: number;
};

/** A footprint of live samples across the match, without inferred links across empty cells. */
export function pathTiles(heat: Heatmap, project: Project): Tile[] {
  const { bounds, grid } = heat;
  const n = grid?.length;
  // The API currently returns 48×48. Keep malformed responses out of the render loop.
  if (!n || n > 128 || !bounds || bounds.length !== 4 || !bounds.every(Number.isFinite)
    || grid.some(row => !Array.isArray(row) || row.length !== n)) return [];
  const [x0, y0, x1, y1] = bounds;
  if (x1 <= x0 || y1 <= y0) return [];
  let max = 0;
  for (const row of grid) for (const value of row) {
    if (!Number.isSafeInteger(value) || value < 0) return [];
    max = Math.max(max, value);
  }
  if (!max) return [];
  const scale = Math.log1p(max);
  const x = Array.from({ length: n + 1 }, (_, i) => project(x0 + (x1 - x0) * i / n, y0)[0]);
  const y = Array.from({ length: n + 1 }, (_, i) => project(x0, y0 + (y1 - y0) * i / n)[1]);
  if (!x.every(Number.isFinite) || !y.every(Number.isFinite)) return [];
  const tiles: Tile[] = [];
  // The API indexes rows upwards from world y0. Canvas Y increases downwards.
  grid.forEach((row, j) => row.forEach((value, i) => {
    if (!value) return;
    tiles.push({
      left: x[i], right: x[i + 1], top: y[j + 1], bottom: y[j],
      north: !grid[j + 1]?.[i], east: !row[i + 1], south: !grid[j - 1]?.[i], west: !row[i - 1],
      density: Math.log1p(value) / scale,
    });
  }));
  return tiles;
}

/** Rasterize once at base zoom. The replay can pan, zoom and animate using one drawImage per frame. */
export function createPathBackdrop(heat: Heatmap, project: Project, size: number): HTMLCanvasElement | null {
  if (typeof document === "undefined" || typeof Path2D === "undefined"
    || !Number.isInteger(size) || size < 1 || size > 4096) return null;
  const tiles = pathTiles(heat, project);
  if (!tiles.length) return null;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const floor = new Path2D(), rim = new Path2D();
  for (const { left: l, top: t, right: r, bottom: b, north, east, south, west } of tiles) {
    // Chamfer only exposed corners. Shared edges stay flush and have no border.
    const cut = Math.min(r - l, b - t) * 0.32;
    const nw = north && west ? cut : 0, ne = north && east ? cut : 0;
    const sw = south && west ? cut : 0, se = south && east ? cut : 0;
    const points = [[l + nw, t], [r - ne, t], [r, t + ne], [r, b - se],
      [r - se, b], [l + sw, b], [l, b - sw], [l, t + nw]];
    const exposed = [north, ne, east, se, south, sw, west, nw];
    floor.moveTo(points[0][0], points[0][1]);
    points.forEach(([x, y], i) => {
      const [nx, ny] = points[(i + 1) % points.length];
      floor.lineTo(nx, ny);
      if (exposed[i]) { rim.moveTo(x, y); rim.lineTo(nx, ny); }
    });
    floor.closePath();
  }
  const unit = size / 640;
  ctx.lineCap = "round";
  ctx.fillStyle = "#0c1422";
  ctx.fillRect(0,0,size,size);
  ctx.fillStyle = "#233448";
  for(let x=0;x<size;x+=16*unit) for(let y=0;y<size;y+=16*unit)
    ctx.fillRect(x,y,unit*1.4,unit*1.4);
  ctx.save();
  ctx.translate(0,5*unit);
  ctx.strokeStyle = "#1f344b";
  ctx.lineWidth = 7 * unit;
  ctx.stroke(rim);
  ctx.restore();
  ctx.strokeStyle = "#080f1c";
  ctx.lineWidth = 5 * unit;
  ctx.stroke(rim);
  const slate = ctx.createLinearGradient(0, 0, size * 0.5, size);
  slate.addColorStop(0, "#293f55");
  slate.addColorStop(1, "#19283d");
  ctx.fillStyle = slate;
  ctx.fill(floor);
  ctx.save();
  ctx.clip(floor);
  ctx.fillStyle = "#86cad8";
  for (const tile of tiles) {
    ctx.globalAlpha = 0.1 * tile.density;
    ctx.fillRect(tile.left, tile.top, tile.right - tile.left, tile.bottom - tile.top);
  }
  ctx.restore();
  ctx.strokeStyle = "#8aa6b9";
  ctx.lineWidth = 1.25 * unit;
  ctx.stroke(rim);
  ctx.textAlign="center";
  ctx.textBaseline="middle";
  for(const [title,wx,wy] of mapLabels(heat.map)){
    const [x,y]=project(wx,wy);
    if(x<20*unit||x>size-20*unit||y<20*unit||y>size-20*unit) continue;
    const site=title==="A"||title==="B";
    if(site){
      ctx.beginPath();
      ctx.arc(x,y,32*unit,0,2*Math.PI);
      ctx.fillStyle="#f4b25730";
      ctx.fill();
      ctx.strokeStyle="#efb45b";
      ctx.setLineDash([4*unit,3*unit]);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.font="800 "+(site?31:12)*unit+"px sans-serif";
    ctx.strokeStyle="#112232";
    ctx.lineWidth=3*unit;
    ctx.strokeText(title,x,y);
    ctx.fillStyle=site?"#ffd796":"#bed0dc";
    ctx.fillText(title,x,y);
  }
  return canvas;
}

function mapLabels(name:string) {
  const key = name?.toLowerCase().replace(/^de_/,"");
  return Object.hasOwn(landmarks,key) ? landmarks[key] : [];
}
