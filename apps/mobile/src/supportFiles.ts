import { ApiError, type Api, type TicketDetail } from "./api.ts";

export interface SupportAttachment {
  id: string;
  filename: string;
  size: number;
}

export type SupportThread = Omit<TicketDetail, "messages"> & {
  messages: (TicketDetail["messages"][number] & { attachments?: SupportAttachment[] })[];
};

export interface SupportUpload {
  name: string;
  uri: string;
  mimeType?: string;
  size?: number;
  file?: Blob;
  bytes?: () => Promise<Uint8Array>;
}

export const SUPPORT_MAX_BYTES = 2 * 1024 * 1024;
export const SUPPORT_MAX_FILES = 3;

const path = (id?: number) => id === undefined ? "/support/tickets" : `/support/tickets/${id}`;

export function isSupportPickerCopy(uri: string, pickerCacheUri: string) {
  try {
    const file = new URL(uri);
    const cache = new URL(pickerCacheUri);
    const directory = cache.pathname.replace(/\/$/, "") + "/";
    const name = decodeURIComponent(file.pathname.slice(directory.length));
    return file.protocol === "file:" && file.host === cache.host && file.pathname.startsWith(directory)
      && !!name && name !== "." && name !== ".." && !/[\/\\\x00]/.test(name);
  } catch {
    return false;
  }
}

export function validSupportSelection(files: SupportUpload[]) {
  return files.length <= SUPPORT_MAX_FILES && files.every(({ name, size }) =>
    /\.(png|jpe?g|txt|log)$/i.test(name) && (size === undefined || (size > 0 && size <= SUPPORT_MAX_BYTES)),
  );
}

export async function submitSupportMessage(api: Api, fields: Record<string, string>, files: SupportUpload[], id?: number) {
  const token = requireToken(api);
  if (files.length === 0) {
    const thread = await api.call<SupportThread>(path(id), fields);
    assertCurrentToken(api, token);
    return thread;
  }
  const body = new FormData();
  for (const [key, value] of Object.entries(fields)) body.append(key, value);
  for (const file of files) {
    if (file.file) body.append("attachments", file.file, file.name);
    else if (file.bytes) {
      // Expo's multipart serializer reads Blob-compatible objects through bytes().
      const nativeFile = { name: file.name, type: file.mimeType || "application/octet-stream", bytes: file.bytes };
      body.append("attachments", nativeFile as unknown as Blob);
    } else throw new Error("The selected attachment could not be read.");
  }
  const response = await fetch(`${api.base}${path(id)}`, {
    method: "POST", body, headers: headers(token), redirect: "error",
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401) api.expireIfCurrent(token);
    const problem = data?.attachments ?? data?.detail;
    throw new ApiError(Array.isArray(problem) ? String(problem[0]) : problem || `HTTP ${response.status}`, response.status);
  }
  assertCurrentToken(api, token);
  return data as SupportThread;
}

export async function getSupportAttachment(api: Api, id: number, file: SupportAttachment) {
  const token = requireToken(api);
  const response = await fetch(`${api.base}${path(id)}/attachments/${encodeURIComponent(file.id)}`, {
    headers: headers(token), redirect: "error", cache: "no-store",
  });
  if (!response.ok) {
    if (response.status === 401) api.expireIfCurrent(token);
    throw new ApiError(`HTTP ${response.status}`, response.status);
  }
  assertCurrentToken(api, token);
  const data = await response.arrayBuffer();
  assertCurrentToken(api, token);
  if (data.byteLength !== file.size || data.byteLength > SUPPORT_MAX_BYTES) throw new Error("Invalid attachment size.");
  return new Uint8Array(data);
}

function requireToken(api: Api): string {
  if (!api.token) throw new ApiError("Sign in to manage support attachments.", 401);
  return api.token;
}

function headers(token: string): Record<string, string> {
  return { Authorization: `Token ${token}` };
}

function assertCurrentToken(api: Api, token: string): void {
  if (!api.isCurrentToken(token)) throw new ApiError("The sign-in session changed.", 401);
}
