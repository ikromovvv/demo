import assert from "node:assert/strict";
import test from "node:test";
import type { Highlight } from "./api.ts";
import { groupHighlightVideos, highlightPage, HIGHLIGHTS_PER_PAGE, orderHighlightVideos, pinnedHighlights } from "./highlightPages.ts";

const range = (length: number) => Array.from({ length }, (_, index) => index + 1);

test("pages can display every returned moment without mounting the whole list", () => {
  for (const count of [0, 1, HIGHLIGHTS_PER_PAGE, HIGHLIGHTS_PER_PAGE + 1, 300]) {
    const moments = range(count);
    const { pages } = highlightPage(moments, 1);
    const displayed = range(pages).flatMap((page) => {
      const slice = highlightPage(moments, page).items;
      assert.ok(slice.length <= HIGHLIGHTS_PER_PAGE);
      return slice;
    });
    assert.deepEqual(displayed, moments);
  }
});

test("after a refresh removes results, an out-of-range page shows the new last page", () => {
  assert.deepEqual(highlightPage(range(HIGHLIGHTS_PER_PAGE + 1), 8), {
    page: 2, pages: 2, items: [HIGHLIGHTS_PER_PAGE + 1],
  });
  assert.deepEqual(highlightPage([], 8), { page: 1, pages: 1, items: [] });
});

const now = Date.parse("2026-12-18T12:00:00Z");
const moment = (id: number, clipId: number, hoursAgo: number, available = true): Highlight => ({
  id, label: "Moment", type: "ace", round: 1, kills: 5, match_id: id, map: "de_mirage",
  at: new Date(now).toISOString(), feedback: "", clip_url: available ? "/video.mp4" : null,
  clip_id: clipId, clip_ready_at: new Date(now - hoursAgo * 3_600_000).toISOString(),
  clip_seconds: 10, poster_url: null, score: null, steamid: "1", clip_options: null,
});

test("video pages collapse duplicate clip IDs and order unseen videos before watched videos", () => {
  const highlights = [moment(1, 1, 2), moment(2, 2, 1), moment(3, 1, 2), moment(4, 3, 3), moment(5, 4, 4, false)];
  const seen = new Set([2]);
  const onEntry = orderHighlightVideos(groupHighlightVideos(highlights), seen, now);
  assert.deepEqual(onEntry.map((group) => group[0].clip_id), [1, 3, 2]);
  assert.deepEqual(onEntry[0].map((highlight) => highlight.id), [1, 3]);

  const remaining = highlights.filter((h) => h.clip_id !== 3);
  const refreshed = highlightPage(orderHighlightVideos(groupHighlightVideos(remaining), seen, now), 2);
  assert.deepEqual(refreshed.items.map((group) => group[0].clip_id), [1, 2]);
  assert.equal(refreshed.page, 1);
});

test("a full response can also fit 300 distinct video cards across pages", () => {
  const groups = groupHighlightVideos(range(300).map((id) => moment(id, id, 2)));
  assert.equal(highlightPage(groups, 1).pages, 25);
  assert.equal(highlightPage(groups, 25).items.at(-1)?.[0].clip_id, 300);
});

test("a new first video does not unmount a playing card at the page boundary", () => {
  const groups = groupHighlightVideos(range(HIGHLIGHTS_PER_PAGE).map((id) => moment(id, id, 2)));
  const key = (group: (typeof groups)[number]) => group[0].clip_id;
  const active = HIGHLIGHTS_PER_PAGE;
  const pin = { active, clip: active, keys: highlightPage(groups, 1).items.map(key) };
  const newer = [...groupHighlightVideos([moment(99, 99, 1)]), ...groups];
  assert.ok(!highlightPage(newer, 1).items.some((group) => key(group) === active));
  assert.deepEqual(pinnedHighlights(newer, pin, key, key)?.map(key), pin.keys);
  assert.equal(pinnedHighlights(newer, null, key, key), null);
  assert.equal(key(highlightPage(newer, 1).items[0]), 99);
  assert.equal(pinnedHighlights(newer.filter((group) => key(group) !== active), pin, key, key), null);
});

test("a pinned moment page uses current results and releases playback if the clip changes or is revoked", () => {
  const items = [moment(1, 20, 2), moment(2, 21, 2)];
  const pin = { active: 2, clip: 21, keys: [1, 2] };
  const key = (highlight: Highlight) => highlight.id;
  const clip = (highlight: Highlight) => highlight.clip_url ? highlight.clip_id : null;
  const changed = { ...items[1], label: "Updated" };
  assert.deepEqual(pinnedHighlights([changed], pin, key, clip), [changed]);
  assert.equal(pinnedHighlights([{ ...changed, clip_id: 22 }], pin, key, clip), null);
  assert.equal(pinnedHighlights([{ ...changed, clip_url: null }], pin, key, clip), null);
});
