const assert = require("node:assert/strict");
const { test } = require("node:test");
const { filterTournaments, hasRegistrationSpace } = require("../lib/tournament-directory.ts");

const rows = [
  { id: 9, name: "Oʻzbekiston Open", owner: "Niko", status: "open", players: 3, max_players: 8 },
  { id: 7, name: "İstanbul Invitational", owner: "Selin", status: "running", players: 8, max_players: 8 },
  { id: 4, name: "Élite Cup", owner: "Niko", status: "finished", players: 8, max_players: 8 },
];

test("tournament discovery combines status with name and organizer while preserving API order", () => {
  assert.deepEqual(filterTournaments(rows, "", "all", "en").map((row) => row.id), [9, 7, 4]);
  assert.deepEqual(filterTournaments(rows, " NIKO ", "all", "en").map((row) => row.id), [9, 4]);
  assert.deepEqual(filterTournaments(rows, "elite niko", "finished", "en").map((row) => row.id), [4]);
  assert.deepEqual(filterTournaments(rows, "elite niko", "running", "en"), []);
  assert.deepEqual(filterTournaments(rows, "istanbul", "running", "tr").map((row) => row.id), [7]);
  assert.deepEqual(filterTournaments(rows, "o'zbekiston", "open", "uz").map((row) => row.id), [9]);
  assert.deepEqual(rows.map((row) => row.id), [9, 7, 4]);
});

test("a tournament offers registration only while open and below capacity", () => {
  assert.equal(hasRegistrationSpace(rows[0]), true);
  assert.equal(hasRegistrationSpace({ ...rows[0], players: 8 }), false);
  assert.equal(hasRegistrationSpace({ ...rows[0], players: 9 }), false);
  for (const status of ["running", "finished", "cancelled"]) {
    assert.equal(hasRegistrationSpace({ ...rows[0], status }), false);
  }
});
