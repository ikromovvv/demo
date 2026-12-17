import assert from "node:assert/strict";
import { test } from "node:test";
import { Api } from "./api.ts";
import { translate } from "./i18n.ts";
import { replayStorageErrorKey } from "./replayStorage.ts";

test("positions and heatmap quota errors retain localized recovery copy", async (t) => {
  const api = new Api("https://demo.example", "token");
  const controller = new AbortController();
  let code: string;
  t.mock.method(globalThis, "fetch", async (_url: string, init: RequestInit) => {
    assert.equal(init.signal, controller.signal);
    return Response.json({ code, detail: "Fallback" }, { status: 403 });
  });
  for (const [reason, key] of [
    ["replay_storage_full", "replayStorage.full"],
    ["replay_storage_unknown", "replayStorage.unknown"],
    ["permission_denied", undefined],
  ] as const) {
    code = reason;
    for (const path of ["/matches/42/positions?round=2", "/matches/42/heatmap?side=T"]) {
      await assert.rejects(api.call(path, undefined, "GET", controller.signal), (error) => {
        assert.equal(replayStorageErrorKey(error), key);
        if (key) {
          const translations = ["en", "uz", "de", "es", "fr", "pt", "ru", "tr"].map((lang) =>
            translate(lang as Parameters<typeof translate>[0])(key));
          assert.equal(new Set(translations).size, 8);
          assert.ok(translations.every((message) => message && message !== key));
        }
        return true;
      });
    }
  }
  assert.equal(replayStorageErrorKey(Object.assign(new Error(), { code: "replay_storage_full", status: 404 })), undefined);
});
