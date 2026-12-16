import assert from "node:assert/strict";
import { test } from "node:test";
import { adr, apiBase, board, insecureRemote, score, show } from "./logic.ts";

const teams = [{ name: "A", players: ["1", "2"], score: 13 }, { name: "B", players: ["3"], score: 8 }];

test("server address is normalised", () => {
  assert.equal(apiBase("192.168.1.5:8000"), "http://192.168.1.5:8000/api/v1");
  assert.equal(apiBase(" https://demo.example/api/v1/ "), "https://demo.example/api/v1");
  assert.equal(apiBase("HTTPS://demo.example/"), "https://demo.example/api/v1");
  for (const bad of ["", "ftp://x", "http://a b", "http://user@evil.com", "http://x?y=1"]) assert.equal(apiBase(bad), null, bad);
});

test("plain http is only quiet on the local network", () => {
  for (const ok of ["http://localhost:8000", "http://192.168.0.9", "http://10.1.2.3", "http://172.20.0.1", "https://demo.example"])
    assert.equal(insecureRemote(ok), false, ok);
  for (const bad of ["http://demo.example", "http://172.32.0.1", "http://192.168.evil.com", "http://8.8.8.8"])
    assert.equal(insecureRemote(bad), true, bad);
});

test("score is read from my side", () => {
  assert.deepEqual(score(teams, "3"), { mine: 8, theirs: 13, won: false });
  assert.deepEqual(score(teams, "1"), { mine: 13, theirs: 8, won: true });
  assert.deepEqual(score(teams, null), { mine: 13, theirs: 8, won: null });
  assert.equal(score([], "1"), null);
});

test("scoreboard order, adr and blanks", () => {
  const row = (steamid: string, kills: number) => ({ steamid, name: steamid, kills, deaths: 5, assists: 0, damage: 1000, rounds: 21 });
  assert.deepEqual(board(teams, [row("1", 3), row("2", 9), row("3", 1)]).map((g) => g.rows.map((r) => r.steamid)), [["2", "1"], ["3"]]);
  assert.equal(adr(row("1", 1)), 47.6);
  assert.equal(adr({ ...row("1", 1), rounds: 0 }), null);
  assert.equal(show(null), "–");
  assert.equal(show(1.234, 2), "1.23");
});
