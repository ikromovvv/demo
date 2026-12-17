export const MAX_LOGO_BYTES = 2 * 1024 * 1024;
const SIDE = 48;
const EMPTY = "A".repeat(384);

export function validMark(mark: unknown): mark is string {
  return typeof mark === "string" && mark.length === 391
    && /^[0-9A-F]{6}:[A-Za-z0-9+/]{384}$/.test(mark) && !mark.endsWith(EMPTY);
}

export function markAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "logo_mark_available" in response
    && response.logo_mark_available === true;
}

// Check the PNG signature and IHDR before handing any file to the browser decoder.
export function pngSize(data: ArrayBuffer) {
  if (data.byteLength < 33 || data.byteLength > MAX_LOGO_BYTES) return null;
  const header = new DataView(data);
  if (header.getUint32(0) !== 0x89504e47 || header.getUint32(4) !== 0x0d0a1a0a
    || header.getUint32(8) !== 13 || header.getUint32(12) !== 0x49484452) return null;
  const width = header.getUint32(16), height = header.getUint32(20);
  return width && height && width <= 2048 && height <= 2048 ? { width, height } : null;
}

// Alpha is the silhouette for transparent PNGs. On an opaque background use dark ink.
export function makeMark(pixels: Uint8ClampedArray, width: number, height: number, light: boolean) {
  if (![width, height].every((n) => Number.isInteger(n) && n > 0 && n <= SIDE)
    || pixels.length !== width * height * 4) return null;
  const transparent = pixels.some((v, i) => i % 4 === 3 && v < 128);
  const mask = new Uint8Array(288);
  const top = Math.floor((SIDE - height) / 2), left = Math.floor((SIDE - width) / 2);
  for (let i = 0; i < width * height; i++) {
    const p = i * 4;
    const bright = pixels[p] * 299 + pixels[p + 1] * 587 + pixels[p + 2] * 114 >= 128000;
    if (pixels[p + 3] < 128 || (!transparent && bright !== light)) continue;
    const bit = (top + Math.floor(i / width)) * SIDE + left + i % width;
    mask[bit >> 3] |= 128 >> (bit % 8);
  }
  return mask.some(Boolean) ? btoa(String.fromCharCode(...mask)) : null;
}

export function markPath(mark: string) {
  if (!validMark(mark)) return "";
  const bytes = atob(mark.slice(7));
  let path = "";
  for (let y = 0; y < SIDE; y++) {
    let start = -1;
    for (let x = 0; x <= SIDE; x++) {
      const on = x < SIDE && (bytes.charCodeAt(y * 6 + (x >> 3)) & (128 >> (x % 8)));
      if (on && start < 0) start = x;
      if (!on && start >= 0) {
        path += `M${start} ${y}h${x - start}v1H${start}Z`;
        start = -1;
      }
    }
  }
  return path;
}

export async function readLogo(file: File) {
  if (file.size > MAX_LOGO_BYTES) return null;
  const data = await file.arrayBuffer();
  const size = pngSize(data);
  if (!size) return null;
  const image = await createImageBitmap(new Blob([data], { type: "image/png" }));
  try {
    if (image.width !== size.width || image.height !== size.height) return null;
    const scale = SIDE / Math.max(image.width, image.height);
    const canvas = document.createElement("canvas");
    const width = canvas.width = Math.max(1, Math.round(image.width * scale));
    const height = canvas.height = Math.max(1, Math.round(image.height * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    ctx.drawImage(image, 0, 0, width, height);
    const rgba = ctx.getImageData(0, 0, width, height).data;
    const dark = makeMark(rgba, width, height, false);
    const light = makeMark(rgba, width, height, true);
    return dark || light ? { primary: (dark ?? light)!, alternate: dark && light !== dark ? light : null } : null;
  } finally {
    image.close();
  }
}
