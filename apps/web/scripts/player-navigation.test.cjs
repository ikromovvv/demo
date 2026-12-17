const assert = require("node:assert/strict");
const { test } = require("node:test");
const { API_URL, getPublicProfile } = require("../lib/api.ts");
const { playerProfilePath, playerNameFromSegment } = require("../lib/player-navigation.ts");

test("an exact username becomes one route segment and round trips", () => {
  for (const [query, path, username] of [
    ["  Player_8.2  ", "/players/Player_8.2", "Player_8.2"],
    ["Jalol+@oʻyin", "/players/Jalol%2B%40o%CA%BByin", "Jalol+@oʻyin"],
    ["a".repeat(150), `/players/${"a".repeat(150)}`, "a".repeat(150)],
  ]) {
    assert.equal(playerProfilePath(query), path);
    assert.equal(playerNameFromSegment(path.slice("/players/".length)), username);
  }
});

test("profile requests preserve the encoded username, cancellation, and status", async (t) => {
  const { signal } = new AbortController();
  const username = "Jalol+@oʻyin";
  const response = { username, sections: { stats: false, matches: false, highlights: false } };
  let status = 200;
  const fetch = t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify(response), { status }));

  assert.deepEqual(await getPublicProfile(username, signal), response);
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.equal(url, `${API_URL}/players/Jalol%2B%40o%CA%BByin`);
  assert.equal(options.signal, signal);

  for (const failedStatus of [404, 503]) {
    status = failedStatus;
    await assert.rejects(getPublicProfile(username), { status: failedStatus });
  }
});

test("invalid names cannot escape the player route or reach the profile API", () => {
  for (const input of ["", " ", ".", "..", "a/b", "a\\b", "a?b", "a#b", "a b", "%2F", "\ud800", "a".repeat(151)]) {
    assert.equal(playerProfilePath(input), null, input);
  }

  for (const segment of [".", "..", "%2e%2E", "a%2Fb", "a%5Cb", "a%00b", "a%0A", "%252F", "%E0%A4%A", "%", "%20a"]) {
    assert.equal(playerNameFromSegment(segment), null, segment);
  }
});
