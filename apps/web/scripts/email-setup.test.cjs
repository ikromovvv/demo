const assert = require("node:assert/strict");
const { test } = require("node:test");
const { emailSetupCode, validSetupEmail } = require("../lib/email-setup.ts");

test("email setup accepts reasonable addresses and rejects malformed input", () => {
  assert.equal(validSetupEmail(" Owner+demo@cs.example.test "), true);
  for (const address of ["", "owner", "owner@", "owner@@example.test", "owner@example", "owner@-domain.test", ".owner@example.test", "a..b@example.test", "owner@exam ple.test"]) {
    assert.equal(validSetupEmail(address), false, address);
  }
});

test("email setup accepts pasted codes and preserves initial zeros", () => {
  assert.equal(emailSetupCode(" 012-345\n"), "012345");
  assert.equal(emailSetupCode("before 01234567 after"), "012345");
  assert.equal(emailSetupCode("one, two, three"), "");
});
