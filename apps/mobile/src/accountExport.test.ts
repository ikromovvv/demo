import assert from "node:assert/strict";
import { test } from "node:test";
import { saveAccountExport, writeExport } from "./account/saveAccountExport.ts";

const contents = '{\n "format": "demolens-export-1", "profile": {"id": 42}\n}\n';
const json = (body = contents) => new Response(body, { headers: { "Content-Type": "application/json; charset=utf-8" } });
function fixture() {
  const controller = new AbortController();
  const saved: string[] = [];
  let expired = 0;
  let current = true;
  const api = {
    base: "https://demo.example.test/api/v1",
    token: "test-token",
    isCurrentToken: (token: string | null, signal?: AbortSignal) => !!token && api.token === token && !signal?.aborted,
    expireIfCurrent: () => { expired += 1; },
  };
  return {
    controller, api, saved, expireCount: () => expired,
    switchAccount: () => { current = false; },
    args: {
      api, accountId: 42, signal: controller.signal, isCurrent: () => current,
      pickDestination: async () => (data: string) => { saved.push(data); },
    },
  };
}

test("account export uses the authenticated GET and preserves JSON text", async () => {
  const f = fixture();
  let requests = 0;
  assert.equal(await saveAccountExport({
    ...f.args,
    request: async (url, options) => {
      requests += 1;
      assert.equal(url, "https://demo.example.test/api/v1/auth/me/export");
      assert.deepEqual(options, {
        method: "GET",
        headers: { Accept: "application/json", Authorization: "Token test-token" },
        redirect: "error",
        signal: f.controller.signal,
      });
      return json();
    },
  }), "saved");
  assert.equal(requests, 1);
  assert.deepEqual(f.saved, [contents]);
});

test("folder picker cancellation and account switches avoid requesting private data", async () => {
  for (const code of ["ERR_PICKER_CANCELLED", "ERR_FILE_PICKING_CANCELLED", "switch"]) {
    const f = fixture();
    assert.equal(await saveAccountExport({
      ...f.args,
      pickDestination: async () => {
        if (code !== "switch") throw Object.assign(new Error("picker"), { code });
        f.switchAccount();
        return () => assert.fail("stale save");
      },
      request: async () => assert.fail("stale request"),
    }), "cancelled");
  }
});

test("token rotation, cancellation and stale 401 prevent writes or sign-out", async () => {
  for (const outcome of ["rotate", "abort", "401"]) {
    const f = fixture();
    assert.equal(await saveAccountExport({
      ...f.args,
      request: async () => {
        if (outcome === "rotate") f.api.token = "new-token";
        if (outcome === "abort") f.controller.abort();
        if (outcome === "401") f.switchAccount();
        return outcome === "401" ? new Response(null, { status: 401 }) : json();
      },
    }), "cancelled");
    assert.equal(f.expireCount(), 0);
    assert.deepEqual(f.saved, []);
  }
});

test("an active 401 expires only the captured session", async () => {
  const f = fixture();
  assert.equal(await saveAccountExport({
    ...f.args,
    request: async () => new Response(null, { status: 401 }),
  }), "error");
  assert.equal(f.expireCount(), 1);
  assert.deepEqual(f.saved, []);
});

test("malformed, foreign and non-JSON export responses never reach storage", async () => {
  const partial = new Response(contents, { status: 206, headers: { "Content-Type": "application/json" } });
  for (const response of [json("{"), json(contents.replace("42", "99")), json("{}"), new Response(contents), partial]) {
    const f = fixture();
    assert.equal(await saveAccountExport({ ...f.args, request: async () => response }), "error");
    assert.deepEqual(f.saved, []);
  }
});

test("an account switch while reading the response body blocks the write", async () => {
  const f = fixture();
  const response = json();
  response.text = async () => {
    f.switchAccount();
    return contents;
  };
  assert.equal(await saveAccountExport({ ...f.args, request: async () => response }), "cancelled");
  assert.deepEqual(f.saved, []);
});

test("a failed write removes the newly created partial file", async () => {
  const f = fixture();
  let cleaned = false;
  assert.equal(await saveAccountExport({
    ...f.args,
    request: async () => json(),
    pickDestination: async () => (data) => writeExport({
      createFile: (name, mime) => {
        assert.equal(name, "export.json");
        assert.equal(mime, "application/json");
        return {
          write: (text) => {
            assert.equal(text, contents);
            throw new Error("disk full");
          },
          delete: () => { cleaned = true; },
        };
      },
    }, "export.json", data),
  }), "error");
  assert.equal(cleaned, true);
});
