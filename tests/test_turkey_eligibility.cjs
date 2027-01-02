const test = require("node:test");
const assert = require("node:assert/strict");
const Eligibility = require("../turkey-eligibility.js");

test("recognises explicit Turkey, Turkish cities and worldwide locations", () => {
  for (const location of ["Türkiye", "Turkey", "Kocaeli", "İstanbul", "Ankara", "Worldwide", "Remote - Anywhere", "Global"]) {
    assert.equal(Eligibility.classify({ location }).status, "eligible", location);
  }
});

test("recognises explicit country-only restrictions", () => {
  for (const location of ["US Only", "USA Only", "United States", "UK", "United Kingdom", "Germany", "France", "Canada", "Australia"]) {
    assert.equal(Eligibility.classify({ location }).status, "restricted", location);
  }
});

test("does not assume broad regions or unqualified remote jobs include Turkey", () => {
  for (const location of ["Europe", "EMEA", "Asia", "Remote", "Remote - Europe", "Mc Lean", ""]) {
    assert.equal(Eligibility.classify({ location }).status, "verify", location);
  }
});

test("uses explicit residence or work-authorisation requirements in job text", () => {
  assert.equal(Eligibility.classify({ location: "Remote", summary: "Candidates must be located in the United States." }).status, "restricted");
  assert.equal(Eligibility.classify({ location: "Remote", summary: "Applicants must be in Germany or Austria." }).status, "restricted");
  assert.equal(Eligibility.classify({ location: "Remote", summary: "Only applicants from Turkey may apply." }).status, "eligible");
});

test("does not treat an incidental mention of a country as a location restriction", () => {
  const result = Eligibility.classify({ location: "Remote", summary: "We work with our teams in the United States and Germany." });
  assert.equal(result.status, "verify");
});

test("flags conflicting location and description requirements for manual review", () => {
  assert.equal(Eligibility.classify({ location: "Worldwide", summary: "Candidates must be located in the United States." }).status, "verify");
  assert.equal(Eligibility.classify({ location: "US Only", summary: "Only applicants from Turkey may apply." }).status, "verify");
});

test("returns an evidence explanation for each status", () => {
  for (const job of [{ location: "Worldwide" }, { location: "US Only" }, { location: "Remote" }]) {
    const result = Eligibility.classify(job);
    assert.ok(["eligible", "restricted", "verify"].includes(result.status));
    assert.ok(result.label.length > 0);
    assert.ok(result.reason.length > 0);
  }
});
