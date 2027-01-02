const test = require("node:test");
const assert = require("node:assert/strict");
const nextSteps = require("../application-next-step.js");

const url = "https://careers.example.com/jobs/123";
const activeJob = overrides => Object.assign({
  id: "job-1",
  title: "Software Engineer",
  company: "Example",
  location: "Türkiye",
  summary: "Remote role.",
  url,
  status: "yeni",
  availability: "active",
  availabilityCheckedAt: "2027-01-01T08:00:00Z"
}, overrides || {});

test("URL validation accepts only absolute HTTP and HTTPS addresses", () => {
  assert.equal(nextSteps.hasHttpUrl("https://example.com/job"), true);
  assert.equal(nextSteps.hasHttpUrl("http://example.com/job"), true);
  assert.equal(nextSteps.hasHttpUrl("#"), false);
  assert.equal(nextSteps.hasHttpUrl("javascript:alert(1)"), false);
  assert.equal(nextSteps.hasHttpUrl("//example.com/job"), false);
  assert.equal(nextSteps.hasHttpUrl("not a URL"), false);
});

test("active jobs with unresolved Turkey location receive a location verification step", () => {
  const step = nextSteps.getNextStep(activeJob({ location: "Europe" }), "2027-01-02");
  assert.equal(step.code, "location-verify");
  assert.equal(step.queueable, true);
  assert.match(step.detail, /Türkiye'den/);
});

test("unknown visa policy becomes an explicit employer verification step", () => {
  const step = nextSteps.getNextStep(activeJob({ location: "Türkiye" }), "2027-01-02");
  assert.equal(step.code, "visa-unknown");
  assert.match(step.label, /Vize/);
});

test("authorization requirements are distinguished from sponsorship uncertainty", () => {
  const step = nextSteps.getNextStep(activeJob({
    location: "Türkiye",
    summary: "Must already be authorized to work in the United States."
  }), "2027-01-02");
  assert.equal(step.code, "work-authorization");
});

test("link status is surfaced before suggesting a new application", () => {
  assert.equal(nextSteps.getNextStep(activeJob({ availability: "closed" }), "2027-01-02").code, "link-closed");
  assert.equal(nextSteps.getNextStep(activeJob({ availability: "suspected_closed" }), "2027-01-02").code, "link-suspected-closed");
  assert.equal(nextSteps.getNextStep(activeJob({ availability: "unreachable" }), "2027-01-02").code, "link-unreachable");
  assert.equal(nextSteps.getNextStep(activeJob({ availability: "unknown", availabilityCheckedAt: "2027-01-01T08:00:00Z", availabilityHttpStatus: 403 }), "2027-01-02").code, "link-unknown");
  assert.equal(nextSteps.getNextStep(activeJob({ availability: "unknown", availabilityCheckedAt: "" }), "2027-01-02").code, "link-unchecked");
});

test("missing and unsafe application URLs are not treated as working links", () => {
  const step = nextSteps.getNextStep(activeJob({ url: "javascript:alert(1)" }), "2027-01-02");
  assert.equal(step.code, "missing-link");
});

test("applied jobs without a follow-up date are prompted to schedule one", () => {
  const step = nextSteps.getNextStep(activeJob({ status: "basvuruldu" }), "2027-01-02");
  assert.equal(step.code, "schedule-followup");
  assert.equal(step.priority, 1);
});

test("overdue and current follow-ups receive higher priority than ordinary checks", () => {
  const overdue = nextSteps.getNextStep(activeJob({ status: "basvuruldu", followUpDate: "2026-12-31" }), "2027-01-02");
  const today = nextSteps.getNextStep(activeJob({ status: "mulakat", followUpDate: "2027-01-02" }), "2027-01-02");
  assert.equal(overdue.code, "followup-overdue");
  assert.equal(today.code, "followup-today");
  assert.equal(overdue.priority, 0);
  assert.equal(today.priority, 0);
});

test("accepted, rejected and career portal records stay outside the action queue", () => {
  const jobs = [
    activeJob({ id: "accepted", status: "kabul" }),
    activeJob({ id: "rejected", status: "red" }),
    activeJob({ id: "portal", listingType: "career_portal" })
  ];
  assert.deepEqual(nextSteps.getActionQueue(jobs, "2027-01-02"), []);
});

test("queue is sorted by urgency and then score without mutating original jobs", () => {
  const jobs = [
    activeJob({ id: "apply", location: "Türkiye", summary: "Remote role. Visa sponsorship available.", score: 70 }),
    activeJob({ id: "late-followup", status: "basvuruldu", followUpDate: "2027-01-04", score: 95 }),
    activeJob({ id: "due-followup", status: "basvuruldu", followUpDate: "2027-01-01", score: 40 }),
    activeJob({ id: "missing-link", url: "#", score: 99 })
  ];
  const queue = nextSteps.getActionQueue(jobs, "2027-01-02");
  assert.deepEqual(queue.map(job => job.id), ["due-followup", "missing-link", "late-followup", "apply"]);
  assert.equal(Object.hasOwn(jobs[0], "_nextStep"), false);
  assert.equal(queue[0]._nextStep.code, "followup-overdue");
});

test("malformed history and non-array inputs are handled safely", () => {
  assert.equal(nextSteps.hasApplicationHistory({ history: "applied" }), false);
  assert.equal(nextSteps.getNextStep(null, "2027-01-02"), null);
  assert.deepEqual(nextSteps.getActionQueue(null, "2027-01-02"), []);
});
