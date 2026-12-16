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
