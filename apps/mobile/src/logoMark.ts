const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
const side = 48;
const size = side * side / 8;

export const LOGO_COLORS = ["FFFFFF", "67E8F9", "FFC667", "F9A8D4", "86EFAC"] as const;
export const LOGO_GRID_SIZE = 16;

export function isLogoMark(value: unknown): value is string {
  return typeof value === "string" && value.length === 391
    && /^[0-9A-F]{6}:[A-Za-z0-9+/]{384}$/.test(value)
    && /[^A]/.test(value.slice(7));
}

export function readLogoMark(value: string | undefined) {
  const bits = new Uint8Array(size);
  if (!isLogoMark(value)) return { color: LOGO_COLORS[0], bits };
  for (let i = 7, offset = 0; i < value.length; i += 4) {
    const a = alphabet.indexOf(value[i]);
    const b = alphabet.indexOf(value[i + 1]);
    const c = alphabet.indexOf(value[i + 2]);
    const d = alphabet.indexOf(value[i + 3]);
    bits[offset++] = (a << 2) | (b >> 4);
    bits[offset++] = (b << 4) | (c >> 2);
    bits[offset++] = (c << 6) | d;
  }
  return { color: value.slice(0, 6), bits };
}

export function writeLogoMark(color: string, bits: Uint8Array): string {
  if (bits.length !== size || !/^[0-9A-F]{6}$/.test(color) || !bits.some(Boolean)) return "";
  let value = color + ":";
  for (let i = 0; i < bits.length; i += 3) {
    const [a, b, c] = [bits[i], bits[i + 1], bits[i + 2]];
    value += alphabet[a >> 2] + alphabet[((a & 3) << 4) | (b >> 4)]
      + alphabet[((b & 15) << 2) | (c >> 6)] + alphabet[c & 63];
  }
  return value;
}

function pixel(bits: Uint8Array, x: number, y: number) {
  const i = side * y + x;
  return (bits[i >> 3] & (128 >> (i & 7))) !== 0;
}

export function fillLogoCell(bits: Uint8Array, cell: number): boolean {
  const x = (cell % LOGO_GRID_SIZE) * 3;
  const y = Math.floor(cell / LOGO_GRID_SIZE) * 3;
  for (let row = y; row < y + 3; row++) {
    for (let col = x; col < x + 3; col++) if (!pixel(bits, col, row)) return false;
  }
  return true;
}

export function toggleLogoCell(bits: Uint8Array, cell: number) {
  const filled = fillLogoCell(bits, cell);
  const next = bits.slice();
  const x = (cell % LOGO_GRID_SIZE) * 3;
  const y = Math.floor(cell / LOGO_GRID_SIZE) * 3;
  for (let row = y; row < y + 3; row++) {
    for (let col = x; col < x + 3; col++) {
      const i = row * side + col;
      const mask = 128 >> (i & 7);
      next[i >> 3] = filled ? next[i >> 3] & ~mask : next[i >> 3] | mask;
    }
  }
  return next;
}

export function logoMarkPath(bits: Uint8Array): string {
  let path = "";
  for (let y = 0; y < side; y++) {
    for (let x = 0; x < side;) {
      if (!pixel(bits, x, y)) { x++; continue; }
      const start = x;
      while (x < side && pixel(bits, x, y)) x++;
      const width = x - start;
      path += `M${start} ${y}h${width}v1h-${width}z`;
    }
  }
  return path;
}

export function logoMarkAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "logo_mark_available" in response
    && response.logo_mark_available === true;
}
