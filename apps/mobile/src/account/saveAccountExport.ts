import type { Api } from "../api.ts";

const MIME = "application/json";
type ExportApi = Pick<Api, "base" | "token" | "isCurrentToken" | "expireIfCurrent">;
type SaveExport = (data: string) => void;
type ExportResult = "saved" | "cancelled" | "error";

export function isExportPickerCancelled(error: unknown): boolean {
  if (!error || typeof error !== "object" || !("code" in error)) return false;
  return error.code === "ERR_PICKER_CANCELLED" || error.code === "ERR_FILE_PICKING_CANCELLED";
}

export function writeExport(
  directory: { createFile(name: string, mimeType: string): { write(data: string): void; delete(): void } },
  name: string,
  data: string,
) {
  const file = directory.createFile(name, MIME);
  try {
    file.write(data);
  } catch (error) {
    try { file.delete(); } catch { /* The selected provider may deny deletion. */ }
    throw error;
  }
}

export async function saveAccountExport({
  api, accountId, signal, isCurrent, pickDestination, request = fetch,
}: {
  api: ExportApi;
  accountId: number;
  signal: AbortSignal;
  isCurrent: () => boolean;
  pickDestination: () => Promise<SaveExport | null>;
  request?: typeof fetch;
}): Promise<ExportResult> {
  const token = api.token;
  const active = () => !!token && api.isCurrentToken(token, signal) && isCurrent();
  if (!active()) return "cancelled";

  try {
    const save = await pickDestination();
    if (!save || !active()) return "cancelled";
    const response = await request(`${api.base}/auth/me/export`, {
      method: "GET",
      headers: { Accept: MIME, Authorization: `Token ${token}` },
      redirect: "error",
      signal,
    });
    if (!active()) return "cancelled";
    if (response.status === 401) api.expireIfCurrent(token, signal);
    if (response.status !== 200 || response.redirected ||
      response.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== MIME) {
      return "error";
    }
    const data = await response.text();
    if (!active()) return "cancelled";
    const parsed = JSON.parse(data);
    if (parsed?.format !== "demolens-export-1" || parsed?.profile?.id !== accountId) return "error";
    save(data);
    return "saved";
  } catch (error) {
    return !active() || isExportPickerCancelled(error) ? "cancelled" : "error";
  }
}
