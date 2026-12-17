import { ApiError, type Api, type Demo } from "./api.ts";
import { demoState, waitForDemo } from "./demoStatus.ts";
import type { Key } from "./i18n.ts";

export type UploadStatus = { key: Key; detail?: string };

export async function uploadDemoForSession(
  api: Api,
  token: string,
  signal: AbortSignal,
  upload: (authorization: string) => Promise<{ status: number; body: string }>,
  show: (status: UploadStatus) => void,
): Promise<boolean> {
  const isCurrent = () => api.isCurrentToken(token, signal);
  if (!isCurrent()) return false;
  show({ key: "uploading" });
  try {
    const response = await upload(`Token ${token}`);
    if (!isCurrent()) return false;
    if (response.status === 401) {
      api.expireIfCurrent(token, signal);
      return false;
    }
    if (response.status < 200 || response.status >= 300) {
      show({ key: "upError", detail: errorDetail(response.body) });
      return false;
    }
    const demo = await waitForDemo(
      JSON.parse(response.body) as Demo,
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
