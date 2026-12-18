/** A deployable tactical mesh authored in glTF axes. Its world origin and unit scale are explicit. */
export type ReplayGeometry = { file: string; origin: [number, number, number]; unitsPerMeter: number };
const MAX_BYTES = 12 * 1024 * 1024;

export function replayGeometryConfig(value: unknown): ReplayGeometry | null {
  if (!value || typeof value !== "object") return null;
  const {file, origin, unitsPerMeter} = value as ReplayGeometry;
  if (typeof file !== "string" || !/^[a-z0-9_-]{1,80}\.glb$/i.test(file)) return null;
  if (!Array.isArray(origin) || origin.length !== 3 || !origin.every(n => typeof n === "number" && Number.isFinite(n) && Math.abs(n) <= 100000)) return null;
  if (!Number.isFinite(unitsPerMeter) || unitsPerMeter <= 0 || unitsPerMeter > 10000) return null;
  return {file, origin, unitsPerMeter};
}

export function validateReplayGLB(bytes: ArrayBuffer): boolean {
  if (bytes.byteLength < 20 || bytes.byteLength > MAX_BYTES) return false;
  const data = new DataView(bytes);
  if (data.getUint32(0, true) !== 0x46546c67 || data.getUint32(4, true) !== 2
    || data.getUint32(8, true) !== bytes.byteLength || data.getUint32(16, true) !== 0x4e4f534a) return false;
  const length = data.getUint32(12, true);
  if (length > bytes.byteLength - 20 || length > 1024 * 1024) return false;
  try {
    const document = JSON.parse(new TextDecoder().decode(bytes.slice(20, 20 + length)));
    if (document.asset?.version !== "2.0" || !Array.isArray(document.meshes) || !document.meshes.length) return false;
    // Keep tactical assets self-contained. Textures and extensions add network or decoder dependencies.
    return !document.images?.length && !document.extensionsUsed?.length && !document.extensionsRequired?.length
      && Array.isArray(document.buffers) && document.buffers.length === 1 && !("uri" in document.buffers[0])
      && Array.isArray(document.accessors) && document.accessors.length <= 512
      && document.accessors.every((a: {count: number}) => Number.isInteger(a.count) && a.count >= 0 && a.count <= 300000)
      && (document.nodes?.length ?? 0) <= 256 && document.meshes.length <= 128;
  } catch {
    return false;
  }
}

export async function loadReplayGeometry(map: string, signal: AbortSignal) {
  const response = await fetch("/replay-geometry/manifest.json", {signal});
  if (!response.ok) return null;
  const manifest = await response.json();
  if (!manifest || !Object.hasOwn(manifest, map)) return null;
  const config = replayGeometryConfig(manifest[map]);
  if (!config) return null;
  const binary = await fetch("/replay-geometry/" + config.file, {signal});
  if (!binary.ok || !binary.body) return null;
  const reader = binary.body.getReader();
  const parts: Uint8Array<ArrayBuffer>[] = [];
  let length = 0;
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done) break;
      length += value.length;
      if (length > MAX_BYTES) {
        await reader.cancel();
        return null;
      }
      parts.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const output = new Uint8Array(length);
  let offset = 0;
  for (const part of parts) {
    output.set(part, offset);
    offset += part.length;
  }
  return validateReplayGLB(output.buffer) ? {config, data: output.buffer} : null;
}
