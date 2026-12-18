const { test } = require("node:test");
const assert = require("node:assert/strict");
const { bestMoments } = require("../lib/moments.ts");

test("moment index separates players and rounds and retains only ordered evidence", () => {
  const event = (tick, victim, attacker = "me", round = 1) => ({ tick, victim, attacker, round, weapon: "ak47" });
  const kills = [event(30,"B"), event(10,"A"), event(20,"C"), event(30,"me"), event(10,"D","other"), event(30,"E","me",2)];
  const original = structuredClone(kills);
  const h = { type:"multi_kill", round:1, player:"me", evidence_ticks:[10,30], start_tick:1, end_tick:31 };
  const moments = bestMoments({ kills, tickrate:64, players:[], rounds:[],
    highlights:[h, {...h,type:"wallbang"}, {...h,player:"other"}, {...h,round:2,type:"round_winner"}] }, "me", key => key);
  assert.deepEqual(moments.map(m => [m.key,m.kills.map(k => k.victim)]), [["1:me",["A","B"]],["1:other",["D"]]]);
  assert.deepEqual(kills,original);
});
