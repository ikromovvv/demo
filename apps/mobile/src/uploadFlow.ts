import { ApiError, type Api, type Demo } from "./api.ts";
import { demoState, waitForDemo } from "./demoStatus.ts";
import type { Key } from "./i18n.ts";

export type UploadStatus = { key: Key; detail?: string; percent?: number };
type TransferProgress = { bytesSent: number; totalBytes: number };
const CS2_MAGIC = [80, 66, 68, 69, 77, 83, 50, 0]; // PBDEMS2\0

export async function hasDemoHeader(open: () => {
  readBytes: (length: number) => Promise<Uint8Array>;
  close: () => void;
}): Promise<boolean> {
  const file = open();
  try {
    const header = await file.readBytes(CS2_MAGIC.length);
    return header.length === CS2_MAGIC.length && CS2_MAGIC.every((byte, index) => header[index] === byte);
  } finally {
    file.close();
  }
}

export async function uploadDemoForSession(
  api: Api,
  token: string,
  signal: AbortSignal,
  upload: (authorization: string, signal: AbortSignal, onProgress: (progress: TransferProgress) => void) =>
    Promise<{ status: number; body: string }>,
  show: (status: UploadStatus) => void,
  accepted?: () => void,
): Promise<boolean> {
  const isCurrent = () => api.isCurrentToken(token, signal);
  if (!isCurrent()) return false;
  show({ key: "uploading" });
  let transferring = true;
  let lastPercent = -1;
  try {
    const response = await upload(`Token ${token}`, signal, ({ bytesSent, totalBytes }) => {
      if (!transferring || !isCurrent() || !Number.isFinite(bytesSent) || !Number.isFinite(totalBytes) ||
          bytesSent < 0 || totalBytes <= 0) return;
      const percent = Math.floor(Math.min(1, bytesSent / totalBytes) * 100);
      if (percent <= lastPercent) return;
      lastPercent = percent;
      show({ key: "uploading", percent });
    });
    transferring = false;
    if (!isCurrent()) return false;
    if (response.status === 401) {
      api.expireIfCurrent(token, signal);
      return false;
    }
    if (response.status < 200 || response.status >= 300) {
      show({ key: "upError", detail: errorDetail(response.body) });
      return false;
    }
    const initial = JSON.parse(response.body) as Demo;
    demoState(initial);
    accepted?.();
    const demo = await waitForDemo(
      initial,
      (id, pollSignal) => {
        if (!isCurrent()) throw new Error("The upload session ended.");
        return api.call<Demo>(`/demos/${id}`, undefined, undefined, pollSignal);
      },
      (current) => { if (isCurrent()) show({ key: demoState(current).key }); },
      undefined,
      undefined,
      signal,
    );
    if (!isCurrent()) return false;
    if (!demo) {
      show({ key: "upTimeout" });
      return false;
    }
    show({ key: demoState(demo).key, detail: demo.status === "failed" ? demo.error : undefined });
    return !!demo.match_id && (demo.status === "analyzed" || demo.status === "ready");
  } catch (error) {
    if (isCurrent()) show({ key: "upError", detail: error instanceof ApiError ? error.message : undefined });
    return false;
  } finally {
    transferring = false;
  }
}

function errorDetail(body: string): string | undefined {
  try {
    const data = JSON.parse(body);
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.file) && typeof data.file[0] === "string") return data.file[0];
  } catch {
    // A network intermediary can return a non-JSON response.
  }
}
