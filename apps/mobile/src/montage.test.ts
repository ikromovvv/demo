import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, ApiError, type Clip, type MatchDetail } from "./api.ts";
import { CLIP_DEFAULTS, CLIP_FORMATS, clipCost, clipHudMode, clipStorageErrorKey, hudPaletteAvailable, localizedHudAvailable, withHudLanguage, withHudPalette, normalizeClipOptions, withClipHud, availableUhdSurcharge, effectiveUhdSurcharge, withUhdSurcharge, renderRequestErrorKey } from "./logic.ts";
import { autoMontageRounds, crossMatchMontageRequest, existingMontage, MAX_MONTAGE_ROUNDS, MONTAGE_CREDITS, montageRequest, montageRounds, repeatCrossMatchMontage, toggleMontageRound } from "./match/montageOptions.ts";

import { translate } from "./i18n.ts";
import { enabledLanguages } from "./locale.ts";

const player = { steamid: "me", kills: 20, deaths: 12, assists: 5, rating: 1.2 };
const rounds = Array.from({ length: 14 }, (_, index) => ({ number: index + 1 }));
const highlight = (round_number: number, type: string, steamid = "me") => ({ round_number, type, label: type, steamid });

test("suggestions use the strongest unique rounds of the signed-in player in this match", () => {
  const match: Pick<MatchDetail, "mine" | "rounds" | "highlights"> = { mine: player, rounds, highlights: [
    ...rounds.slice(0, 8).map(({ number }) => highlight(number, "entry_frag")),
    highlight(11, "ace"), highlight(13, "4k"), highlight(9, "clutch"), highlight(13, "4k"),
    highlight(14, "ace", "opponent"), highlight(99, "ace"),
  ] };
  const eligible = montageRounds(match);
  assert.deepEqual(autoMontageRounds(eligible), [1, 2, 3, 9, 11, 13]);
  assert.deepEqual(eligible.find(({ round }) => round === 13)?.types, ["4k"]);
  assert.ok(!eligible.some(({ round }) => round === 14 || round === 99));
  assert.deepEqual(montageRounds({ ...match, mine: null }), []);
});

test("selection is capped at 12 and the request rejects absent and ineligible rounds", () => {
  const eligible = montageRounds({ mine: player, rounds, highlights: rounds.map(({ number }) => highlight(number, "ace")) });
  const selected = rounds.reduce((selection, { number }) => toggleMontageRound(selection, number), [] as number[]);
  assert.equal(selected.length, MAX_MONTAGE_ROUNDS);
  assert.deepEqual(toggleMontageRound(selected, 2), selected.filter((round) => round !== 2));
  assert.equal(montageRequest("me", eligible, [...selected, 13], { template: "classic" }), null);
  assert.equal(montageRequest("me", eligible, [99], { template: "classic" }), null);
  assert.equal(montageRequest("me", eligible, [], { template: "classic" }), null);
  assert.equal(montageRequest(undefined, eligible, [1], { template: "classic" }), null);
  assert.deepEqual(montageRequest("me", eligible, [3, 1, 3], { template: "classic" })?.rounds, [1, 3]);
  assert.equal(MONTAGE_CREDITS, 5);
});

test("templates and broadcast HUD map to the existing montage API", async (t) => {
  const eligible = montageRounds({ mine: player, rounds, highlights: [highlight(2, "ace")] });
  for (const template of ["classic", "pulse", "cinema"] as const) {
    const request = montageRequest("me", eligible, [2], { template })!;
    assert.equal(request.options.template, template);
    assert.equal(request.options.format, "16:9");
    assert.equal(request.options.hud, true);
    assert.equal(request.options.broadcast_hud, false);
    assert.equal(request.options.beat, false);
    assert.equal(request.options.shake, false);
    assert.equal(request.options.freeze, false);
  }

  assert.deepEqual(CLIP_FORMATS, ["16:9", "4:3", "4:3-stretched", "9:16", "1:1"]);
  for (const format of CLIP_FORMATS) {
    const request = montageRequest("me", eligible, [2], { template: "cinema", format })!;
    assert.equal(request.options.format, format);
    assert.equal(crossMatchMontageRequest(request, 19, [{ match_id: 20, rounds: [1] }])?.options.format, format);
  }

  const request = montageRequest("me", eligible, [2], { template: "hype", format: "4:3-stretched", broadcast: true, shake: true, freeze: true })!;
  assert.equal(request.options.format, "9:16");
  assert.equal(request.options.hud, false);
  assert.equal(request.options.broadcast_hud, true);
  assert.equal(request.options.beat, true);
  assert.equal(request.options.shake, true);
  assert.equal(request.options.freeze, true);
  assert.equal(montageRequest("me", eligible, [2], { template: "hype", broadcast: true, beat: false })?.options.beat, false);

  const fetchCall = t.mock.method(globalThis, "fetch", async () => Response.json({ id: 7, status: "queued" }));
  const response = await new Api("https://demo.example", "token").createMontage(19, request);
  assert.equal(response.status, "queued");
  const [url, init] = fetchCall.mock.calls[0].arguments;
  assert.equal(url, "https://demo.example/api/v1/matches/19/clips");
  assert.equal(init.method, "POST");
  assert.deepEqual(JSON.parse(init.body), request);
});

test("a matching live or ready clip can be reused while failed, all-kills and different styles can be queued", () => {
  const eligible = montageRounds({ mine: player, rounds, highlights: [highlight(2, "ace")] });
  const request = montageRequest("me", eligible, [2], { template: "classic" })!;
  const existing: Clip = {
    id: 2, kind: "montage", round_number: 0, rounds: [2], steamid: "me", player_name: "Player", status: "ready",
    error: "", duration_s: 15, url: "/video", options: request.options, all_kills: false, poster: null, finished_at: null,
  };
  assert.equal(existingMontage([existing], request)?.url, "/video");
  const fourByThree = montageRequest("me", eligible, [2], { template: "classic", format: "4:3" })!;
  assert.equal(existingMontage([existing], fourByThree), undefined);
  assert.equal(existingMontage([existing, { ...existing, id: 8, options: fourByThree.options }], fourByThree)?.id, 8);
  const { shake: _shake, freeze: _freeze, victim_pov: _victimPov, ...legacy } = request.options;
  assert.equal(existingMontage([{ ...existing, options: legacy }], request)?.id, 2);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", victim_pov: true })), undefined);
  assert.equal(existingMontage([{ ...existing, options: { ...existing.options, weapon: "awp" } }], request), undefined);
  assert.equal(existingMontage([{ ...existing, status: "queued" }], request)?.id, 2);
  assert.equal(existingMontage([{ ...existing, status: "failed" }], request), undefined);
  assert.equal(existingMontage([{ ...existing, all_kills: true }], request), undefined);
  assert.equal(existingMontage([{ ...existing, rounds: [], sources: [{ match_id: 1, rounds: [2] }, { match_id: 2, rounds: [2] }] }], request), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "pulse" })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", broadcast: true })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", beat: true })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", shake: true })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", freeze: true })), undefined);
});


test("cross-match montage preserves group order and counts repeated round numbers in different matches", () => {
  const eligible = rounds.map(({ number }) => ({ round: number, types: ["ace"], score: 1 }));
  const first = montageRequest("me", eligible, [1, 2], { template: "pulse" })!;
  const second = { match_id: 30, rounds: [3, 1, 3] };
  const third = { match_id: 20, rounds: [2] };
  const cross = crossMatchMontageRequest(first, 10, [second, third])!;
  assert.deepEqual(cross.sources, [{ match_id: 10, rounds: [1, 2] }, { match_id: 30, rounds: [1, 3] }, third]);
  assert.equal(cross.steamid, "me");
  assert.deepEqual(cross.options, first.options);
  assert.equal("rounds" in cross, false);
  assert.equal(crossMatchMontageRequest(first, 10, []), null);
  assert.equal(crossMatchMontageRequest(first, 10, [second, second]), null);
  assert.equal(crossMatchMontageRequest(first, 10, [{ ...second, rounds: [] }]), null);
  assert.equal(crossMatchMontageRequest(first, 10, [{ ...second, match_id: 10 }]), null);
  assert.equal(crossMatchMontageRequest(first, 10, [{ ...second, rounds: rounds.slice(0, 11).map(({ number }) => number) }]), null);
});

test("cross-match preview and confirmed submission post distinct payloads to the first match", async (t) => {
  const first = montageRequest("me", [{ round: 1, types: ["ace"], score: 1 }], [1], { template: "classic", format: "4:3-stretched", victim_pov: true, uhdSurcharge: 7 })!;
  const request = crossMatchMontageRequest(first, 10, [{ match_id: 20, rounds: [1] }])!;
  assert.equal(request.options.format, "4:3-stretched");
  assert.equal(request.options.victim_pov, true);
  assert.equal(request.options.uhd_surcharge, 7);
  const fetchCall = t.mock.method(globalThis, "fetch", async (_url, init) => Response.json(JSON.parse(init.body).preview
    ? { credit_cost: 8, duration_s: 25, quote: "signed" }
    : { id: 3, status: "queued", sources: request.sources, rounds: [] }));
  const api = new Api("https://demo.example", "token");
  const square = { ...request, options: normalizeClipOptions({ ...request.options, template: "square" }) };
  assert.equal(square.options.format, "1:1");
  for (const payload of [request, square]) {
    const quote = await api.previewCrossMatchMontage(payload);
    assert.deepEqual(quote, { credit_cost: 8, duration_s: 25, quote: "signed" });
    const queued = await api.createCrossMatchMontage(payload, quote.quote);
    assert.equal(queued.status, "queued");
    assert.deepEqual(queued.sources, request.sources);
  }
  const posted = fetchCall.mock.calls.map(({ arguments: [url, init] }) => {
    assert.equal(url, "https://demo.example/api/v1/matches/10/clips");
    assert.equal(init?.method, "POST");
    return JSON.parse(String(init?.body));
  });
  assert.deepEqual(posted, [request, square].flatMap((payload) => [{ ...payload, preview: true }, { ...payload, quote: "signed" }]));
});

test("re-recording a cross-match clip preserves its sources and montage effects", () => {
  const sources = [{ match_id: 29, rounds: [3] }, { match_id: 16, rounds: [1, 4] }];
  const clip: Clip = {
    id: 3, kind: "montage", round_number: 0, rounds: [], sources, steamid: "me", player_name: "Player", status: "ready",
    error: "", duration_s: 25, url: "/video", options: { template: "cinema", freeze: true }, all_kills: false, poster: null, finished_at: null,
  };
  const options = { ...CLIP_DEFAULTS, format: "4:3-stretched", victim_pov: true } as const;
  const request = repeatCrossMatchMontage(clip, options);
  assert.deepEqual(request, { kind: "montage", steamid: "me", sources, options: { ...options, template: "cinema", freeze: true } });
});

test("Square locks recording and montage to 1:1 while Hype stays vertical", () => {
  const ordinary = { ...CLIP_DEFAULTS, format: "4:3" } as const;
  const square = normalizeClipOptions({ ...ordinary, template: "square" });
  assert.equal(square.format, "1:1");
  assert.equal(clipCost("round", ordinary), clipCost("round", square));
  assert.equal(normalizeClipOptions({ ...square, template: "hype" }).format, "9:16");
  const squarePreset = montageRequest("me", [{ round: 1, types: [], score: 0 }], [1], { template: "square", format: "9:16" });
  const cross = crossMatchMontageRequest(squarePreset, 17, [{ match_id: 19, rounds: [2] }]);
  assert.equal(squarePreset?.options.format, "1:1");
  assert.equal(cross?.options.template, "square");
  assert.equal(cross?.options.format, "1:1");
});

test("re-recording a square montage revalidates legacy mixed settings and preserves effects", () => {
  const clip = { kind: "montage", steamid: "me", sources: [{ match_id: 17, rounds: [1] }, { match_id: 19, rounds: [2] }],
    options: { template: "square", broadcast_hud: true, freeze: true } } as Clip;
  const request = repeatCrossMatchMontage(clip, { ...CLIP_DEFAULTS, format: "4:3" });
  assert.equal(request.options.format, "1:1");
  assert.equal(request.options.template, "square");
  assert.equal(request.options.freeze, true);
  assert.deepEqual(request.sources, clip.sources);
});

test("re-editing broadcast HUD permits game HUD or no HUD and retains square format", () => {
  const legacy = normalizeClipOptions({ ...CLIP_DEFAULTS, template: "square", broadcast_hud: true });
  assert.equal(clipHudMode(legacy), "broadcast");
  const game = withClipHud(legacy, "game");
  assert.equal(game.format, "1:1");
  assert.deepEqual([game.hud, game.broadcast_hud], [true, false]);
  const none = withClipHud(game, "none");
  assert.deepEqual([none.hud, none.broadcast_hud], [false, false]);
  const broadcast = withClipHud(none, "broadcast");
  assert.deepEqual([broadcast.hud, broadcast.broadcast_hud], [false, true]);
});

test("4K option is priced by the current capability and remains explicit in the request and quote", () => {
  assert.equal(availableUhdSurcharge({ uhd_available: true, uhd_surcharge: "7" }), null);
  assert.equal(availableUhdSurcharge({ uhd_available: 1, uhd_surcharge: 7 }), null);
  assert.equal(availableUhdSurcharge({ uhd_available: false, uhd_surcharge: 7 }), null);
  assert.equal(availableUhdSurcharge({ uhd_available: true, uhd_surcharge: 0 }), 0);
  const draft = { ...CLIP_DEFAULTS, quality: "2160p", uhd_surcharge: 1 } as const;
  assert.deepEqual(withUhdSurcharge(draft, null), CLIP_DEFAULTS);
  assert.equal(clipCost("moment", withUhdSurcharge(draft, 7)), 9);
  const request = montageRequest("me", [{ round: 1, types: [], score: 1 }], [1], { template: "classic", uhdSurcharge: 0 });
  assert.ok(request);
  assert.equal(request.options.quality, "2160p");
  assert.equal(request.options.uhd_surcharge, 0);
  assert.equal(clipCost("montage", request.options), 4);
  const cross = crossMatchMontageRequest(request, 10, [{ match_id: 20, rounds: [2] }]);
  assert.ok(cross);
  assert.equal(cross.options.uhd_surcharge, 0);
  const restored = repeatCrossMatchMontage({ ...cross, sources: cross.sources } as Clip, CLIP_DEFAULTS);
  assert.equal(restored.options.quality, "1080p");
  assert.ok(!Object.hasOwn(restored.options, "uhd_surcharge"));
});

test("only 4K quotes depend on the delayed 4K capability price", () => {
  for (const quality of ["720p", "1080p", "1440p"] as const) {
    assert.equal(effectiveUhdSurcharge(quality, 7), effectiveUhdSurcharge(quality, null));
  }
  assert.equal(effectiveUhdSurcharge("2160p", null), null);
  assert.equal(effectiveUhdSurcharge("2160p", 7), 7);
  assert.equal(effectiveUhdSurcharge("2160p", 0), 0);
});

test("language is part of the montage identity for both single and cross-match exports", () => {
  for (const flag of [null, false, undefined, "true", 1]) {
    assert.equal(localizedHudAvailable({ localized_hud_available: flag }), false);
  }
  assert.equal(localizedHudAvailable({ localized_hud_available: true }), true);
  const eligible = [{ round: 1, types: ["ace"], score: 1 }];
  const base = { template: "hype", broadcast: true } as const;
  const english = montageRequest("me", eligible, [1], base)!;
  assert.deepEqual(montageRequest("me", eligible, [1], { ...base, hudLanguage: "en" }), english);
  const localized = montageRequest("me", eligible, [1], { ...base, hudLanguage: "uz" })!;
  assert.equal(localized.options.hud_lang, "uz");
  assert.equal(clipCost("montage", localized.options), clipCost("montage", english.options));
  const stored = { ...localized, status: "ready", all_kills: false } as Clip;
  assert.equal(existingMontage([stored], english), undefined);
  assert.equal(existingMontage([stored], localized), stored);
  assert.equal(existingMontage([{ ...stored, options: english.options }], localized), undefined);
  const cross = crossMatchMontageRequest(localized, 1, [{ match_id: 2, rounds: [1] }])!;
  assert.equal(cross.options.hud_lang, "uz");
  const restored = repeatCrossMatchMontage({ ...stored, sources: cross.sources }, withHudLanguage(localized.options, "en"));
  assert.deepEqual(restored.options, english.options);
  assert.equal(withHudLanguage(withClipHud(localized.options, "none"), "ru").hud_lang, undefined);
  assert.equal(montageRequest("me", eligible, [1], { ...base, broadcast: false, hudLanguage: "ru" })!.options.hud_lang, undefined);
});

test("render capacity refusals retain the API code and use translated copy", async (t) => {
  const eligible = montageRounds({ mine: player, rounds, highlights: [highlight(2, "ace")] });
  const request = montageRequest("me", eligible, [2], { template: "classic" })!;
  t.mock.method(globalThis, "fetch", async () => Response.json({
    code: "operator_capacity_unavailable",
    detail: "Server fallback",
  }, { status: 400 }));
  const api = new Api("https://demo.example", "token");
  await assert.rejects(api.createMontage(19, request), (error) => {
    assert.ok(error instanceof ApiError);
    const key = renderRequestErrorKey(error);
    assert.equal(key, "clip.capacityUnavailable");
    const messages = enabledLanguages.map((language) => translate(language)(key));
    assert.equal(new Set(messages).size, enabledLanguages.length);
    assert.ok(messages.every((message) => message.length > 0 && message !== key));
    return true;
  });
});

test("MP4 quota refusals translate queue, preview and saved failures in every language", async (t) => {
  const eligible = montageRounds({ mine: player, rounds, highlights: [highlight(2, "ace")] });
  const request = montageRequest("me", eligible, [2], { template: "classic" })!;
  const cross = crossMatchMontageRequest(request, 19, [{ match_id: 20, rounds: [1] }])!;
  const api = new Api("https://demo.example", "token");
  t.mock.method(globalThis, "fetch", async (_url: string, options: RequestInit) => {
    const body = JSON.parse(String(options.body));
    return Response.json({
      code: body.preview ? "mp4_storage_unknown" : "mp4_storage_full",
      detail: "Server fallback",
    }, { status: 400 });
  });
  const cases = [
    [() => api.createMontage(19, request), "MP4 storage limit exceeded.", "clip.mp4StorageFull"],
    [() => api.previewCrossMatchMontage(cross), "MP4 storage usage is unknown.", "clip.mp4StorageUnknown"],
  ] as const;
  for (const [send, savedError, expected] of cases) {
    await assert.rejects(send, (error) => {
      assert.ok(error instanceof ApiError);
      assert.equal(renderRequestErrorKey(error), expected);
      return true;
    });
    assert.equal(clipStorageErrorKey(savedError), expected);
    const messages = enabledLanguages.map((language) => translate(language)(expected));
    assert.equal(new Set(messages).size, enabledLanguages.length);
    assert.ok(messages.every((message) => message.includes("MP4") && message !== expected));
  }
  assert.equal(clipStorageErrorKey("Unrelated failure"), undefined);
  assert.equal(renderRequestErrorKey(new ApiError("Unrelated failure", 409, "other")), undefined);
});

test("custom HUD palettes preserve cost and distinguish montage exports", () => {
  for (const value of [undefined, null, false, 1, "true"]) {
    assert.equal(hudPaletteAvailable({ hud_palette_available: value }), false);
  }
  assert.equal(hudPaletteAvailable({ hud_palette_available: true }), true);

  const eligible = [{ round: 1, types: ["ace"], score: 1 }];
  const base = { template: "classic", format: "4:3", broadcast: true } as const;
  const standard = montageRequest("me", eligible, [1], base)!;
  const mint = montageRequest("me", eligible, [1], { ...base, hudPalette: "mint" })!;
  const sunset = montageRequest("me", eligible, [1], { ...base, hudPalette: "sunset" })!;
  const off = montageRequest("me", eligible, [1], { ...base, broadcast: false, hudPalette: "mint" })!;
  assert.deepEqual(montageRequest("me", eligible, [1], { ...base, hudPalette: "default" }), standard);
  assert.equal(mint.options.hud_palette, "mint");
  assert.equal(sunset.options.hud_palette, "sunset");
  assert.equal(Object.hasOwn(off.options, "hud_palette"), false);
  assert.equal(clipCost("montage", mint.options), clipCost("montage", standard.options));

  const stored = { ...mint, status: "ready", all_kills: false } as Clip;
  assert.equal(existingMontage([stored], standard), undefined);
  assert.equal(existingMontage([stored], sunset), undefined);
  assert.equal(existingMontage([stored], mint), stored);

  const cross = crossMatchMontageRequest(mint, 1, [{ match_id: 2, rounds: [1] }])!;
  assert.equal(cross.options.hud_palette, "mint");
  const repeat = { ...stored, sources: cross.sources };
  assert.deepEqual(repeatCrossMatchMontage(repeat, withHudPalette(mint.options, "default")).options, standard.options);
  assert.equal(repeatCrossMatchMontage(repeat, sunset.options).options.hud_palette, "sunset");
  assert.equal(Object.hasOwn(withHudPalette(withClipHud(mint.options, "none"), "mint"), "hud_palette"), false);
});

test("unavailable HUD palettes use the mobile locale for render errors", async (t) => {
  const eligible = [{ round: 1, types: ["ace"], score: 1 }];
  const first = montageRequest("me", eligible, [1], { template: "classic", broadcast: true, hudPalette: "mint" })!;
  const cross = crossMatchMontageRequest(first, 1, [{ match_id: 2, rounds: [1] }])!;
  t.mock.method(globalThis, "fetch", async (_url: string, init: RequestInit) => {
    assert.equal(JSON.parse(String(init.body)).options.hud_palette, "mint");
    return Response.json({ code: "hud_palette_unavailable", detail: "Server fallback" }, { status: 400 });
  });

  const api = new Api("https://demo.example", "token");
  await assert.rejects(api.previewCrossMatchMontage(cross), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(renderRequestErrorKey(error), "hud.paletteAgent");
    const messages = enabledLanguages.map((language) => translate(language)("hud.paletteAgent"));
    assert.equal(new Set(messages).size, enabledLanguages.length);
    return true;
  });
});

test("single and cross-match branding survives the quote payload without merging export identities", () => {
  const available = [{ round: 1, types: ["ace"], score: 10 }];
  const plain = montageRequest("me", available, [1], { template: "classic", format: "4:3" })!;
  const styled = montageRequest("me", available, [1], { template: "classic", format: "4:3",
    branding: { intro_text: " Start ", outro_text: "Finish", logo_text: "mx" } })!;
  assert.equal(styled.options.broadcast_hud, false);
  assert.equal(clipCost("montage", styled.options), clipCost("montage", plain.options));
  const clip = { ...styled, status: "ready", all_kills: false } as Clip;
  assert.equal(existingMontage([clip], plain), undefined);
  assert.equal(existingMontage([clip], styled), clip);
  const cross = crossMatchMontageRequest(styled, 1, [{ match_id: 2, rounds: [3] }])!;
  assert.equal(cross.options.intro_text, "Start");
  assert.equal(cross.options.outro_text, "Finish");
  assert.equal(cross.options.logo_text, "MX");
  const saved = { ...clip, sources: cross.sources };
  const repeated = repeatCrossMatchMontage(saved, plain.options);
  assert.deepEqual(repeated.sources, cross.sources);
  assert.deepEqual(repeated.options, plain.options);
  assert.deepEqual(repeatCrossMatchMontage(saved, cross.options), cross);
  assert.equal(montageRequest("me", available, [1], {
    template: "classic", branding: { logo_text: "INVALID" },
  }), null);
});

test("drawn logos identify separate exports and travel with cross-match quotes", async (t) => {
  const logo_mark = "67E8F9:" + "+" + "A".repeat(383);
  const available = [{ round: 1, types: ["ace"], score: 10 }];
  const plain = montageRequest("me", available, [1], { template: "classic", format: "4:3" })!;
  const drawn = montageRequest("me", available, [1], { template: "classic", format: "4:3", branding: { logo_mark } })!;
  assert.equal(drawn.options.logo_mark, logo_mark);
  const clip = { ...drawn, status: "ready", all_kills: false } as Clip;
  assert.equal(existingMontage([clip], plain), undefined);
  assert.equal(existingMontage([clip], drawn), clip);
  const cross = crossMatchMontageRequest(drawn, 1, [{ match_id: 2, rounds: [3] }])!;
  const saved = { ...clip, sources: cross.sources };
  assert.equal(repeatCrossMatchMontage(saved, plain.options).options.logo_mark, undefined);
  assert.equal(repeatCrossMatchMontage(saved, drawn.options).options.logo_mark, logo_mark);
  t.mock.method(globalThis, "fetch", async (_url: string, init: RequestInit) => {
    assert.equal(JSON.parse(String(init.body)).options.logo_mark, logo_mark);
    return Response.json({ code: "logo_mark_unavailable", detail: "Server fallback" }, { status: 400 });
  });
  const api = new Api("https://demo.example", "token");
  await assert.rejects(api.previewCrossMatchMontage(cross), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(renderRequestErrorKey(error), "logo.agent");
    const messages = enabledLanguages.map((language) => translate(language)("logo.agent"));
    assert.equal(new Set(messages).size, enabledLanguages.length);
    return true;
  });
});
