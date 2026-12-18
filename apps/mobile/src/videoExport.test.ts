import assert from "node:assert/strict";
import { test } from "node:test";
import { createVideoExport, type ExportStatus } from "./videoExport.ts";

type Deps = Parameters<typeof createVideoExport>[0];

function fixture(overrides: Partial<Deps> = {}) {
  const states: ExportStatus[] = [];
  const calls: string[] = [];
  let tickets = 0;
  let files = 0;
  const deps: Deps = {
    current: () => true,
    update: (value) => states.push(value),
    refresh: async () => `https://demo.example/video.mp4?signature=${++tickets}`,
    makeFile: () => {
      const uri = `file:///cache/video-${++files}.mp4`;
      return { uri, remove: () => calls.push(`remove ${uri}`) };
    },
    download: async (url, file, _signal, progress) => {
      calls.push(`download ${url} ${file.uri}`);
      progress(3, 10);
      progress(3, 10);
      progress(10, 10);
    },
    allowSave: async () => { calls.push("gallery permission"); return true; },
    allowShare: async () => { calls.push("share availability"); return true; },
    save: async (file) => { calls.push(`save ${file.uri}`); },
    share: async (file) => { calls.push(`share ${file.uri}`); },
    cleanupShared: (file) => calls.push(`retain for receiver ${file.uri}`),
    ...overrides,
  };
  return { exporter: createVideoExport(deps), states, calls, deps };
}

test("sharing is explicit, hands the OS a local MP4 and never requests gallery permission", async () => {
  const { exporter, states, calls } = fixture();
  assert.deepEqual(calls, []);
  await exporter.start("share");
  assert.deepEqual(calls, [
    "share availability",
    "download https://demo.example/video.mp4?signature=1 file:///cache/video-1.mp4",
    "share file:///cache/video-1.mp4",
    "retain for receiver file:///cache/video-1.mp4",
  ]);
  assert.deepEqual(states, [
    { phase: "preparing" }, { phase: "downloading", percent: null },
    { phase: "downloading", percent: 30 }, { phase: "downloading", percent: 100 },
    { phase: "sharing" }, { phase: "idle" },
  ]);
});

test("save checks permission before requesting a ticket, and unavailable sharing avoids downloading", async () => {
  const { exporter, calls, states } = fixture({ allowShare: async () => false, allowSave: async () => false });
  await exporter.start("save");
  await exporter.start("share");
  assert.deepEqual(calls, []);
  assert.deepEqual(states.map(({ phase }) => phase), ["preparing", "noGallery", "preparing", "shareUnavailable"]);
});

test("an expired ticket is renewed once on both native platforms and saved files are removed", async () => {
  for (const [message, status] of [
    ["response has status: 403", 403],
    ["response has status 404", 404],
    ["response has status: 404", 404],
  ] as const) {
    const attempted: string[] = [];
    const { exporter, calls, states } = fixture({
      async download(url) {
        attempted.push(url);
        if (attempted.length === 1) throw new Error(message);
      },
    });
    await exporter.start("save");
    assert.deepEqual(attempted.map((url) => new URL(url).searchParams.get("signature")), ["1", "2"], String(status));
    assert.deepEqual(calls, [
      "gallery permission", "remove file:///cache/video-1.mp4", "save file:///cache/video-2.mp4", "remove file:///cache/video-2.mp4",
    ]);
    assert.equal(states.at(-1)?.phase, "saved");
  }
});

test("a second ticket failure stops retrying and a removed clip cannot reuse a stale ticket", async () => {
  const failed = fixture({ download: async () => { throw new Error("response has status 401"); } });
  await failed.exporter.start("share");
  assert.equal(failed.states.at(-1)?.phase, "shareFailed");
  assert.deepEqual(failed.calls, ["share availability", "remove file:///cache/video-1.mp4", "remove file:///cache/video-2.mp4"]);

  let requests = 0;
  let downloads = 0;
  const removed = fixture({
    refresh: async () => ++requests === 1 ? "https://demo.example/stale.mp4" : "",
    download: async () => { downloads++; throw new Error("response has status 404"); },
  });
  await removed.exporter.start("share");
  assert.equal(requests, 2);
  assert.equal(downloads, 1);
  assert.equal(removed.states.at(-1)?.phase, "shareFailed");
  assert.deepEqual(removed.calls, ["share availability", "remove file:///cache/video-1.mp4"]);
});

test("cancel aborts an active download, blocks concurrent starts and ignores a late completion", async () => {
  const entered = Promise.withResolvers<AbortSignal>();
  const late = Promise.withResolvers<void>();
  const { exporter, calls, states } = fixture({
    async download(_url, _file, signal, progress) {
      entered.resolve(signal);
      await late.promise;
      progress(1, 1);
    },
  });
  const task = exporter.start("share");
  const signal = await entered.promise;
  const parallel = exporter.start("save");
  exporter.cancel();
  assert.equal(signal.aborted, true);
  late.resolve();
  await Promise.all([parallel, task]);
  assert.deepEqual(calls, ["share availability", "remove file:///cache/video-1.mp4"]);
  assert.deepEqual(states.map(({ phase }) => phase), ["preparing", "downloading", "cancelling", "idle"]);
});

test("teardown while getting a ticket skips downloading and suppresses late state", async () => {
  const entered = Promise.withResolvers<AbortSignal>();
  const late = Promise.withResolvers<string>();
  let current = true;
  const { exporter, states, calls } = fixture({
    current: () => current,
    refresh(signal) { entered.resolve(signal); return late.promise; },
  });
  const task = exporter.start("save");
  const signal = await entered.promise;
  current = false;
  exporter.abort();
  assert.equal(signal.aborted, true);
  late.resolve("https://demo.example/stale.mp4");
  await task;
  assert.deepEqual(calls, ["gallery permission"]);
  assert.deepEqual(states, [{ phase: "preparing" }]);
});

test("account replacement suppresses late delivery even if the download ignores abort", async () => {
  const entered = Promise.withResolvers<void>();
  const late = Promise.withResolvers<void>();
  let current = true;
  const { exporter, states, calls } = fixture({
    current: () => current,
    async download() { entered.resolve(); await late.promise; },
  });
  const task = exporter.start("save");
  await entered.promise;
  current = false;
  late.resolve();
  await task;
  assert.deepEqual(calls, ["gallery permission", "remove file:///cache/video-1.mp4"]);
  assert.equal(states.at(-1)?.phase, "downloading");
});

test("a failed native share removes its local file", async () => {
  const { exporter, states, calls } = fixture({ share: async () => { throw new Error("share sheet failed"); } });
  await exporter.start("share");
  assert.equal(states.at(-1)?.phase, "shareFailed");
  assert.equal(calls.at(-1), "remove file:///cache/video-1.mp4");
});
