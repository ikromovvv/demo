import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { getSupportAttachment, isSupportPickerCopy, submitSupportMessage, SUPPORT_MAX_BYTES, validSupportSelection } from "./supportFiles.ts";

test("support file choices are bounded before upload", () => {
  const file = { name: "trace.LOG", uri: "file:///trace.log", size: 10 };
  assert.equal(validSupportSelection([file]), true);
  assert.equal(validSupportSelection([file, file, file, file]), false);
  assert.equal(validSupportSelection([{ ...file, name: "trace.html" }]), false);
  assert.equal(validSupportSelection([{ ...file, size: SUPPORT_MAX_BYTES + 1 }]), false);
});

test("cleanup only targets local copies in the document picker cache", () => {
  const cache = "file:///app/cache/DocumentPicker/";
  assert.equal(isSupportPickerCopy(`${cache}private%20log.txt`, cache), true);
  assert.equal(isSupportPickerCopy("content://documents/trace.log", cache), false);
  assert.equal(isSupportPickerCopy("file:///documents/trace.log", cache), false);
  assert.equal(isSupportPickerCopy(`${cache}../trace.log`, cache), false);
  assert.equal(isSupportPickerCopy(`${cache}..%2Ftrace.log`, cache), false);
});

test("support uploads and downloads use authenticated ticket routes", async (t) => {
  const api = new Api("https://demo.example.com", "test-token");
  const log = { name: "trace.log", uri: "file:///trace.log", size: 3, file: new Blob(["log"]) };
  const fetch = t.mock.method(globalThis, "fetch", async (_url, options?: RequestInit) =>
    options?.method === "POST" ? Response.json({ id: 8 }) : new Response("log"));

  await submitSupportMessage(api, { body: "Context" }, [log], 8);
  const data = await getSupportAttachment(api, 8, { id: "file-id", filename: "trace.log", size: 3 });
  const [[post, postOptions], [get, getOptions]] = fetch.mock.calls.map((call) => call.arguments);
  assert.equal(post, `${api.base}/support/tickets/8`);
  assert.equal((postOptions?.body as FormData).get("body"), "Context");
  assert.equal(((postOptions?.body as FormData).get("attachments") as File).name, "trace.log");
  assert.deepEqual(postOptions?.headers, { Authorization: "Token test-token" });
  assert.equal(get, `${api.base}/support/tickets/8/attachments/file-id`);
  assert.equal(getOptions?.redirect, "error");
  assert.deepEqual(getOptions?.headers, { Authorization: "Token test-token" });
  assert.equal(new TextDecoder().decode(data), "log");
});

test("native support uploads preserve filename and pass file bytes to Expo FormData", async (t) => {
  class NativeFormData {
    readonly parts: [string, unknown][] = [];
    append(name: string, value: unknown) { this.parts.push([name, value]); }
  }
  const original = globalThis.FormData;
  globalThis.FormData = NativeFormData as unknown as typeof FormData;
  t.after(() => { globalThis.FormData = original; });
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ id: 8 }));
  const api = new Api("https://demo.example.com", "test-token");
  const bytes = new TextEncoder().encode("log");
  await submitSupportMessage(api, { body: "Native screenshot log" }, [{
    name: "trace.log", uri: "file:///app/cache/DocumentPicker/random-name", mimeType: "text/plain",
    bytes: async () => bytes,
  }], 8);
  const multipart = fetch.mock.calls[0].arguments[1].body as NativeFormData;
  const [field, part] = multipart.parts[1] as [string, { name: string; type: string; bytes: () => Promise<Uint8Array> }];
  assert.equal(field, "attachments");
  assert.equal(part.name, "trace.log");
  assert.equal(part.type, "text/plain");
  assert.deepEqual(await part.bytes(), bytes);
  assert.equal("uri" in part, false);
});

test("expired responses from old support requests preserve rotated or cleared sessions", async (t) => {
  const api = new Api("https://demo.example.com", "old-token");
  let expirations = 0;
  api.onExpired = () => { expirations++; };
  const log = { name: "trace.log", uri: "file:///trace.log", size: 3, file: new Blob(["log"]) };
  const attachment = { id: "file-id", filename: "trace.log", size: 3 };
  let reply!: (response: Response) => void;
  const fetch = t.mock.method(globalThis, "fetch", () => new Promise<Response>((resolve) => { reply = resolve; }));

  const upload = submitSupportMessage(api, { body: "Context" }, [log]);
  api.token = "rotated-token";
  reply(new Response(null, { status: 401 }));
  await assert.rejects(upload, { status: 401 });
  assert.equal(expirations, 0);
  assert.deepEqual(fetch.mock.calls[0].arguments[1].headers, { Authorization: "Token old-token" });

  const download = getSupportAttachment(api, 8, attachment);
  api.token = null;
  reply(new Response(null, { status: 401 }));
  await assert.rejects(download, { status: 401 });
  assert.equal(expirations, 0);

  await assert.rejects(getSupportAttachment(api, 8, attachment), { status: 401 });
  await assert.rejects(submitSupportMessage(api, { body: "Context" }, []), { status: 401 });
  assert.equal(fetch.mock.callCount(), 2);

  api.token = "current-token";
  const current = getSupportAttachment(api, 8, attachment);
  reply(new Response(null, { status: 401 }));
  await assert.rejects(current, { status: 401 });
  assert.equal(expirations, 1);
});

test("a successful attachment download is discarded after sign-out", async (t) => {
  const api = new Api("https://demo.example.com", "current-token");
  let reply!: (response: Response) => void;
  t.mock.method(globalThis, "fetch", () => new Promise<Response>((resolve) => { reply = resolve; }));
  const download = getSupportAttachment(api, 8, { id: "file-id", filename: "trace.log", size: 3 });
  api.token = null;
  reply(new Response("log"));
  await assert.rejects(download, { status: 401 });
});
