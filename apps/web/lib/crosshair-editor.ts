export const crosshairStyles = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9] as const;
export type CrosshairStyle = typeof crosshairStyles[number];
export type Crosshair = { style: CrosshairStyle; length: number; thickness: number; gap: number; alpha: number; color: string; dot: boolean; outline: 0 | 1 | 2; outlineColor: string; tShape: boolean; recoil: boolean };
export type SavedCrosshair = { name: string; settings: Crosshair };
export const defaultCrosshair: Crosshair = { style: 4, length: 8, thickness: 2, gap: 4, alpha: 255, color: "#38f5bf", dot: false, outline: 1, outlineColor: "#000000", tShape: false, recoil: false };
export const swatches = ["#f84d49", "#38f5bf", "#fce55d", "#8464fd", "#21d4ff", "#ffffff"] as const;
export const ranges = { length: [0, 32], thickness: [1, 8], gap: [0, 24], alpha: [0, 255] } as const;
export type RangeKey = keyof typeof ranges;
const flags = { cl_crosshairdot: "dot", cl_crosshair_t: "tShape", cl_crosshair_recoil: "recoil" } as const;
const dimensions = { cl_crosshair_length: "length", cl_crosshair_thickness: "thickness", cl_crosshair_gap: "gap", cl_crosshaircolor_a: "alpha" } as const;
const channels = ["cl_crosshaircolor_r", "cl_crosshaircolor_g", "cl_crosshaircolor_b"] as const;
const outlineChannels = ["cl_crosshairoutline_r", "cl_crosshairoutline_g", "cl_crosshairoutline_b"] as const;

const inRange = (value: unknown, low: number, high: number): value is number =>
  typeof value === "number" && Number.isInteger(value) && value >= low && value <= high;

export function normalizeCrosshair(value: unknown): Crosshair | null {
  if (value === null || typeof value !== "object") return null;
  const raw = value as Omit<Crosshair, "outline" | "outlineColor"> & { outline: Crosshair["outline"] | boolean; outlineColor?: string };
  if (!crosshairStyles.includes(raw.style) || typeof raw.color !== "string" || !/^#[\da-f]{6}$/i.test(raw.color)) return null;
  const outline = typeof raw.outline === "boolean" ? Number(raw.outline) : raw.outline;
  const outlineColor = raw.outlineColor ?? defaultCrosshair.outlineColor;
  if ((outline !== 0 && outline !== 1 && outline !== 2) || typeof outlineColor !== "string" || !/^#[\da-f]{6}$/i.test(outlineColor)) return null;
  for (const key of Object.keys(ranges) as RangeKey[]) if (!inRange(raw[key], ranges[key][0], ranges[key][1])) return null;
  for (const key of Object.values(flags)) if (typeof raw[key] !== "boolean") return null;
  return { style: raw.style, length: raw.length, thickness: raw.thickness, gap: raw.gap, alpha: raw.alpha, color: raw.color.toLowerCase(),
    dot: raw.dot, outline, outlineColor: outlineColor.toLowerCase(), tShape: raw.tShape, recoil: raw.recoil };
}

function rgb(color: string) { return [1, 3, 5].map((position) => Number.parseInt(color.slice(position, position + 2), 16)); }
function hex(colors: number[]) { return `#${colors.map((number) => number.toString(16).padStart(2, "0")).join("")}`; }

export function consoleCommands(settings: Crosshair): string {
  const value = normalizeCrosshair(settings);
  if (!value) return "";
  const colors = rgb(value.color);
  const outlineColors = rgb(value.outlineColor);
  return [`cl_crosshairstyle ${value.style}`,
    ...Object.entries(dimensions).map(([command, key]) => `${command} ${value[key]}`),
    ...channels.map((command, index) => `${command} ${colors[index]}`),
    `cl_crosshair_drawoutline ${value.outline}`,
    ...outlineChannels.map((command, index) => `${command} ${outlineColors[index]}`),
    ...Object.entries(flags).map(([command, key]) => `${command} ${Number(value[key])}`),
  ].join("; ");
}

export function parseCrosshairCommands(text: string, initial: Crosshair): Crosshair | null {
  if (text.length > 2048) return null;
  const lines = text.split(/[;\r\n]+/).map((line) => line.trim()).filter(Boolean);
  if (!lines.length) return null;
  const output = { ...initial };
  const colors = rgb(initial.color);
  const outlineColors = rgb(initial.outlineColor);
  for (const line of lines) {
    const match = /^(\w+)\s+(\d{1,3})$/.exec(line);
    if (!match) return null;
    const [, command, value] = match;
    const number = Number(value);
    if (command === "cl_crosshairstyle") {
      if (!crosshairStyles.includes(number as CrosshairStyle)) return null;
      output.style = number as CrosshairStyle;
    } else if (command === "cl_crosshair_drawoutline") {
      if (number !== 0 && number !== 1 && number !== 2) return null;
      output.outline = number;
    } else if (Object.hasOwn(dimensions, command)) {
      const key = dimensions[command as keyof typeof dimensions];
      if (!inRange(number, ranges[key][0], ranges[key][1])) return null;
      output[key] = number;
    } else if (Object.hasOwn(flags, command)) {
      if (number > 1) return null;
      output[flags[command as keyof typeof flags]] = number === 1;
    } else {
      const channel = channels.findIndex((name) => name === command);
      const outlineChannel = outlineChannels.findIndex((name) => name === command);
      if ((channel < 0 && outlineChannel < 0) || number > 255) return null;
      if (channel >= 0) colors[channel] = number;
      else outlineColors[outlineChannel] = number;
    }
  }
  output.color = hex(colors);
  output.outlineColor = hex(outlineColors);
  return normalizeCrosshair(output);
}

export const crosshairStorageKey = (accountId: number) => `demolens:crosshair:v1:${accountId}`;

export function readSavedCrosshairs(raw: string | null): SavedCrosshair[] {
  if (!raw) return [];
  try {
    const stored: unknown = JSON.parse(raw);
    if (!Array.isArray(stored)) return [];
    return stored.slice(0, 12).flatMap((entry) => {
      const settings = normalizeCrosshair(entry?.settings);
      const name = typeof entry?.name === "string" ? entry.name.trim() : "";
      return settings && name && name.length <= 32 ? [{ name, settings }] : [];
    });
  } catch { return []; }
}
