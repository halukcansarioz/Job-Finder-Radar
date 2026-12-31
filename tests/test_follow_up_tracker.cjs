const test = require("node:test");
const assert = require("node:assert/strict");
const tracker = require("../follow-up-tracker.js");

test("date-only validation accepts real calendar dates and leap days", () => {
  assert.equal(tracker.isValidDateOnly("2028-02-29"), true);
  assert.equal(tracker.isValidDateOnly("2027-02-29"), false);
  assert.equal(tracker.isValidDateOnly("2027-13-01"), false);
  assert.equal(tracker.isValidDateOnly("2027-2-01"), false);
  assert.equal(tracker.isValidDateOnly("not-a-date"), false);
});

test("daysUntil compares calendar days without time-zone offsets", () => {
  assert.equal(tracker.daysUntil("2027-01-02", "2027-01-01"), 1);
  assert.equal(tracker.daysUntil("2026-12-31", "2027-01-01"), -1);
  assert.equal(tracker.daysUntil("2027-01-01", "2027-01-01"), 0);
  assert.equal(tracker.daysUntil("invalid", "2027-01-01"), null);
});

test("classifyDate identifies overdue, today, upcoming, later and missing dates", () => {
  assert.equal(tracker.classifyDate("2026-12-30", "2026-12-31"), "overdue");
  assert.equal(tracker.classifyDate("2026-12-31", "2026-12-31"), "today");
  assert.equal(tracker.classifyDate("2027-01-07", "2026-12-31"), "upcoming");
  assert.equal(tracker.classifyDate("2027-01-08", "2026-12-31"), "later");
  assert.equal(tracker.classifyDate("", "2026-12-31"), "none");
});

test("summary counts follow-ups by status and tracks unscheduled jobs", () => {
  const jobs = [
    { id: "a", followUpDate: "2026-12-30" },
    { id: "b", followUpDate: "2026-12-31" },
    { id: "c", followUpDate: "2027-01-03" },
    { id: "d", followUpDate: "2027-01-20" },
    { id: "e", followUpDate: "" }
  ];
  assert.deepEqual(tracker.getSummary(jobs, "2026-12-31"), {
    total: 4, overdue: 1, today: 1, upcoming: 1, later: 1, unscheduled: 1
  });
});

test("due list includes overdue and the selected window, ordered by date", () => {
  const jobs = [
    { id: "future", company: "Z", followUpDate: "2027-01-10" },
    { id: "today", company: "B", followUpDate: "2026-12-31" },
    { id: "past", company: "A", followUpDate: "2026-12-20" },
    { id: "soon", company: "C", followUpDate: "2027-01-02" },
    { id: "later", company: "D", followUpDate: "2027-02-01" }
  ];
  assert.deepEqual(
    tracker.getDueJobs(jobs, "2026-12-31", 7).map(job => job.id),
    ["past", "today", "soon"]
  );
});

test("due list uses company/title as a deterministic tie breaker", () => {
  const jobs = [
    { id: "z", company: "Zen", title: "Developer", followUpDate: "2027-01-01" },
    { id: "a", company: "Acme", title: "Engineer", followUpDate: "2027-01-01" }
  ];
  assert.deepEqual(tracker.getDueJobs(jobs, "2027-01-01").map(job => job.id), ["a", "z"]);
});

test("summary and due list accept missing or malformed collections safely", () => {
  assert.equal(tracker.getSummary(null, "2027-01-01").total, 0);
  assert.deepEqual(tracker.getDueJobs(null, "2027-01-01"), []);
  assert.equal(tracker.getSummary([{ followUpDate: "2027-99-99" }], "2027-01-01").unscheduled, 1);
});

test("due list does not mutate original job objects", () => {
  const job = { id: "x", followUpDate: "2027-01-02" };
  const result = tracker.getDueJobs([job], "2027-01-01");
  assert.equal(Object.hasOwn(job, "_daysUntilFollowUp"), false);
  assert.equal(result[0]._daysUntilFollowUp, 1);
});
