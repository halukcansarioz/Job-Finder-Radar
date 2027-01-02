const test = require("node:test");
const assert = require("node:assert/strict");
const freshness = require("../publication-freshness.js");

const NOW = new Date("2027-01-02T12:00:00.000Z");
const publishedDaysAgo = days => new Date(NOW.getTime() - days * 24 * 60 * 60 * 1000).toISOString();

test("classifies publication dates into new, current, recent and old ranges", () => {
  assert.equal(freshness.classify(publishedDaysAgo(0), NOW).status, "new");
  assert.equal(freshness.classify(publishedDaysAgo(7), NOW).status, "new");
  assert.equal(freshness.classify(publishedDaysAgo(8), NOW).status, "current");
  assert.equal(freshness.classify(publishedDaysAgo(30), NOW).status, "current");
  assert.equal(freshness.classify(publishedDaysAgo(31), NOW).status, "recent");
  assert.equal(freshness.classify(publishedDaysAgo(60), NOW).status, "recent");
  assert.equal(freshness.classify(publishedDaysAgo(61), NOW).status, "old");
});

test("missing and malformed publication dates have no freshness label", () => {
  assert.equal(freshness.classify("", NOW), null);
  assert.equal(freshness.classify(null, NOW), null);
  assert.equal(freshness.classify("not-a-date", NOW), null);
  assert.equal(freshness.classify("x".repeat(51), NOW), null);
});

test("future publication dates are marked for review rather than as new", () => {
  const future = new Date(NOW.getTime() + 60 * 60 * 1000).toISOString();
  assert.deepEqual(freshness.classify(future, NOW), {
    status: "future",
    label: "Tarih kontrolü",
    css: "bg-amber-50 text-amber-800 border-amber-200",
    ageDays: null
  });
});

test("formats normalized timestamps with a stable UTC calendar date", () => {
  assert.equal(
    freshness.formatDate("2027-01-02T23:30:00-05:00"),
    "3 Oca 2027"
  );
  assert.equal(freshness.formatDate("invalid"), "");
});

test("classification does not mutate the supplied date or now values", () => {
  const value = publishedDaysAgo(2);
  const now = new Date(NOW.getTime());
  const before = now.getTime();
  freshness.classify(value, now);
  assert.equal(now.getTime(), before);
});
