import { API_URL, call, getToken, type TicketDetail } from "./api";

export interface TicketAttachment {
  id: string;
  filename: string;
  size: number;
}

export type AttachmentTicket = Omit<TicketDetail, "messages"> & {
  messages: (TicketDetail["messages"][number] & { attachments?: TicketAttachment[] })[];
};

export function ticketFiles(form: HTMLFormElement): File[] {
  return new FormData(form).getAll("attachments").filter((value): value is File =>
    value instanceof File && value.name !== "",
  );
}

function detailPath(ticketId?: number, staff = false) {
  const base = staff ? "/admin/support" : "/support/tickets";
  return ticketId === undefined ? base : `${base}/${ticketId}`;
}

export function submitTicket(fields: Record<string, string | number | boolean>, files: File[], ticketId?: number, staff = false) {
  if (files.length === 0) {
    return call<AttachmentTicket>(detailPath(ticketId, staff), {
      method: "POST", body: JSON.stringify(fields), headers: { "Content-Type": "application/json" },
    });
  }
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.set(name, String(value));
  for (const file of files) body.append("attachments", file);
  return call<AttachmentTicket>(detailPath(ticketId, staff), { method: "POST", body });
}

export async function downloadTicketFile(ticketId: number, file: TicketAttachment, staff = false) {
  const token = getToken();
  const res = await fetch(`${API_URL}${detailPath(ticketId, staff)}/attachments/${encodeURIComponent(file.id)}`, {
    cache: "no-store", redirect: "error",
    headers: token ? { Authorization: `Token ${token}` } : {},
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = file.filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
