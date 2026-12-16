import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, type Clip, type MatchDetail } from "./api.ts";
import { autoMontageRounds, existingMontage, MAX_MONTAGE_ROUNDS, MONTAGE_CREDITS, montageRequest, montageRounds, toggleMontageRound } from "./match/montageOptions.ts";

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

  const request = montageRequest("me", eligible, [2], { template: "hype", broadcast: true, shake: true, freeze: true })!;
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
    error: "", duration_s: 15, url: "/video", options: request.options, all_kills: false,
  };
  assert.equal(existingMontage([existing], request)?.url, "/video");
  const { shake: _shake, freeze: _freeze, ...legacy } = request.options;
  assert.equal(existingMontage([{ ...existing, options: legacy }], request)?.id, 2);
  assert.equal(existingMontage([{ ...existing, status: "queued" }], request)?.id, 2);
  assert.equal(existingMontage([{ ...existing, status: "failed" }], request), undefined);
  assert.equal(existingMontage([{ ...existing, all_kills: true }], request), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "pulse" })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", broadcast: true })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", beat: true })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", shake: true })), undefined);
  assert.equal(existingMontage([existing], montageRequest("me", eligible, [2], { template: "classic", freeze: true })), undefined);
});
