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


test("finds country-scoped remote locations, not only country-only labels", () => {
  for (const location of ["Remote - United States", "Remote Germany", "Remote in Canada", "Toronto, Canada (Remote)"]) {
    assert.equal(Eligibility.classify({ location }).status, "restricted", location);
  }
});

test("treats work-authorisation requirements as a manual check, not a legal verdict", () => {
  for (const summary of [
    "Candidates must already be authorized to work in the United States without sponsorship.",
    "Applicants must have the right to work in the UK.",
    "Must be eligible to work in Germany.",
    "Must hold a valid work permit in Canada."
  ]) {
    const result = Eligibility.classify({ location: "Remote", summary });
    assert.equal(result.status, "verify", summary);
    assert.match(result.reason, /çalışma hakkı|çalışma izni/);
  }
});

test("flags unavailable visa sponsorship even when the location says worldwide", () => {
  for (const summary of [
    "Visa sponsorship is not available for this role.",
    "We do not offer visa sponsorship.",
    "The company is unable to provide visa sponsorship.",
    "Must not require visa sponsorship."
  ]) {
    assert.equal(Eligibility.classify({ location: "Worldwide", summary }).status, "verify", summary);
  }
});

test("does not flag sponsorship that the employer offers", () => {
  const result = Eligibility.classify({
    location: "Worldwide",
    summary: "Visa sponsorship may be available for qualified candidates."
  });
  assert.equal(result.status, "eligible");
});


test("keeps exact short country names and explicit geography ahead of generic sponsorship text", () => {
  assert.equal(Eligibility.classify({ location: "UK" }).status, "restricted");
  assert.equal(Eligibility.classify({
    location: "US Only",
    summary: "Visa sponsorship is not available for this role."
  }).status, "restricted");
});


test("recognises common employer refusals to sponsor visas or work visas", () => {
  for (const summary of [
    "We don't sponsor visas for this role.",
    "We cannot sponsor work visas.",
    "The company will not sponsor any visa.",
    "The employer is unable to sponsor H1B or other visas."
  ]) {
    assert.equal(Eligibility.classify({ location: "Worldwide", summary }).status, "verify", summary);
  }
});


test("uses explicit location labels inside descriptions as geographic evidence", () => {
  const solvativeExample = "AI/ML Engineer Company: Solvative Experience: 2-3 Years Employment Type: Full-Time Location: India-Remote About Solvative";
  assert.equal(Eligibility.classify({ location: "Asia", summary: solvativeExample }).status, "restricted");
  assert.equal(Eligibility.classify({ location: "Remote", summary: "Work location: United Kingdom" }).status, "restricted");
  assert.equal(Eligibility.classify({ location: "Remote", summary: "Job location: Turkey" }).status, "eligible");
});

test("does not infer a geographic restriction from an unlabelled country mention", () => {
  const result = Eligibility.classify({
    location: "Remote",
    summary: "Our product is used by customers in India, Germany and the United States."
  });
  assert.equal(result.status, "verify");
});
