import assert from "node:assert/strict";
import { test } from "node:test";
import type { RoundCoachAnalysis, RoundCoachEvent } from "./api.ts";
import { translate } from "./i18n.ts";
import { roundEventTime, selectedRoundAnalysis } from "./match/roundCoachData.ts";

const event: RoundCoachEvent = { kind: "death", tick: 1600, seconds: 12.5 };
const rounds: RoundCoachAnalysis[] = [
  { round: 2, events: [], review: "insufficient" },
  { round: 4, events: [event], review: "early_death" },
  { round: 5, events: [], review: "insufficient" },
];

test("round selection starts at recorded evidence and retains an explicit empty round", () => {
  assert.equal(selectedRoundAnalysis(rounds, null)?.round, 4);
  assert.equal(selectedRoundAnalysis(rounds, 5)?.round, 5);
  assert.equal(selectedRoundAnalysis(rounds, 99)?.round, 4);
  assert.equal(selectedRoundAnalysis([rounds[0], rounds[2]], null)?.round, 2);
  assert.equal(selectedRoundAnalysis([], null), undefined);
});

test("round start is shown at zero seconds and missing time uses the recorded tick", () => {
  const render = (item: RoundCoachEvent, lang: "en" | "uz") => {
    const time = roundEventTime(item, lang);
    return translate(lang)(time.key, { value: time.value });
  };
  assert.equal(render({ ...event, seconds: 0 }, "en"), "0 s after round start");
  assert.equal(render(event, "en"), "12.5 s after round start");
  assert.match(render(event, "uz"), /^Raund boshlanganidan 12[.,]5 soniya keyin$/);
  for (const seconds of [null, NaN, Infinity, -1]) {
    assert.equal(render({ ...event, seconds }, "en"), "Tick 1600");
    assert.equal(render({ ...event, seconds }, "uz"), "1600-tik");
  }
});
