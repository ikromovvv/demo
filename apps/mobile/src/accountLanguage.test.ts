import assert from "node:assert/strict";
import { test } from "node:test";
import { saveAccountLanguage } from "./account/saveAccountLanguage.ts";
import type { Api } from "./api.ts";

function client(reply: (signal?: AbortSignal) => unknown) {
  let token = "original";
  const calls: Array<{ url: string; body: unknown; method?: string; signal?: AbortSignal }> = [];
  const api: Pick<Api, "call" | "isCurrentToken"> = {
    isCurrentToken: (credential, signal) => credential === token && !signal?.aborted,
    async call<T>(url: string, body?: unknown, method?: string, signal?: AbortSignal) {
      calls.push({ url, body, method, signal });
      return (await reply(signal)) as T;
    },
  };
  return { api, calls, switchCredential: () => { token = "replacement"; } };
}

test("saving the current app language updates only the authenticated profile language", async () => {
  const { api, calls } = client(() => ({ id: 8, language: "tr" }));
  const { signal } = new AbortController();
  assert.equal(await saveAccountLanguage(api, "original", 8, "tr", signal), true);
  assert.deepEqual(calls, [{ url: "/auth/me", body: { language: "tr" }, method: "PATCH", signal }]);
});

test("an already stale or aborted session sends no request", async () => {
  const { api, calls, switchCredential } = client(() => { throw new Error("unexpected request"); });
  const controller = new AbortController();
  controller.abort();
  assert.equal(await saveAccountLanguage(api, "original", 8, "ru", controller.signal), false);
  switchCredential();
  assert.equal(await saveAccountLanguage(api, "original", 8, "ru", new AbortController().signal), false);
  assert.equal(calls.length, 0);
});

test("a response after credential rotation does not acknowledge the write", async () => {
  let resolve!: (value: { id: number; language: string }) => void;
  const deferred = new Promise<{ id: number; language: string }>((done) => { resolve = done; });
  const { api, switchCredential } = client(() => deferred);
  const saving = saveAccountLanguage(api, "original", 8, "ru", new AbortController().signal);
  switchCredential();
  resolve({ id: 8, language: "ru" });
  assert.equal(await saving, false);
});

test("acknowledgment must match the requested language and the signed-in owner", async () => {
  for (const reply of [{ id: 8, language: "en" }, { id: 9, language: "ru" }, undefined]) {
    const { api } = client(() => reply);
    await assert.rejects(saveAccountLanguage(api, "original", 8, "ru", new AbortController().signal),
      /language did not match/);
  }
});

test("saving language preferences sends the base locale code to the account", async () => {
  for (const language of ["es", "pt", "de", "fr"] as const) {
    const { api, calls } = client(() => ({ id: 8, language }));
    const { signal } = new AbortController();
    assert.equal(await saveAccountLanguage(api, "original", 8, language, signal), true);
    assert.deepEqual(calls, [{ url: "/auth/me", body: { language }, method: "PATCH", signal }]);
  }
});
