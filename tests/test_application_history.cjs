const test = require("node:test");
const assert = require("node:assert/strict");
const history = require("../application-history.js");

test("date validation accepts real dates and leap days only", () => {
  assert.equal(history.isValidDateOnly("2028-02-29"), true);
  assert.equal(history.isValidDateOnly("2027-02-29"), false);
  assert.equal(history.isValidDateOnly("2027-00-01"), false);
  assert.equal(history.isValidDateOnly("2027-12-32"), false);
  assert.equal(history.isValidDateOnly("2027-2-01"), false);
});

test("normalisation rejects malformed records and trims notes", () => {
  const items = history.normalizeHistory([
    { id: "1", type: "applied", date: "2027-01-01", note: "  Gönderildi  " },
    { id: "2", type: "unknown", date: "2027-01-01" },
    { id: "3", type: "interview", date: "2027-02-30" },
    null
  ]);
  assert.deepEqual(items, [{ id: "1", type: "applied", date: "2027-01-01", note: "Gönderildi" }]);
});

test("normalisation limits notes to 2000 characters", () => {
  const [item] = history.normalizeHistory([
    { type: "note", date: "2027-01-01", note: "x".repeat(2500) }
  ]);
  assert.equal(item.note.length, 2000);
});

test("append preserves existing history and does not mutate original array", () => {
  const original = [{ id: "old", type: "note", date: "2027-01-01", note: "Ön not" }];
  const result = history.appendEvent(original, {
    id: "new", type: "applied", date: "2027-01-02", note: "Başvuruldu"
  });
  assert.equal(original.length, 1);
  assert.equal(result.length, 2);
  assert.equal(result[1].type, "applied");
});

test("append rejects invalid events and duplicate identifiers", () => {
  assert.throws(() => history.appendEvent([], { type: "applied", date: "bad" }), TypeError);
  const existing = [{ id: "same", type: "note", date: "2027-01-01", note: "" }];
  assert.throws(
    () => history.appendEvent(existing, { id: "same", type: "note", date: "2027-01-02", note: "" }),
    /zaten mevcut/
  );
});

test("history is capped at the latest 100 valid events", () => {
  const events = Array.from({ length: 120 }, (_, index) => ({
    id: String(index),
    type: "note",
    date: "2027-01-01",
    note: String(index)
  }));
  const result = history.normalizeHistory(events);
  assert.equal(result.length, 100);
  assert.equal(result[0].id, "20");
});

test("timeline sorts by date descending and newest entry first on equal dates", () => {
  const items = [
    { id: "old", type: "note", date: "2027-01-01", note: "Old" },
    { id: "first", type: "applied", date: "2027-01-03", note: "" },
    { id: "last", type: "interview", date: "2027-01-03", note: "" }
  ];
  assert.deepEqual(history.getTimeline(items).map(item => item.id), ["last", "first", "old"]);
});

test("applied event records date and moves eligible jobs to applied status", () => {
  const original = { id: "job", status: "kaydedildi" };
  const updated = history.applyEvent(original, {
    id: "event-1", type: "applied", date: "2027-01-05", note: "LinkedIn üzerinden"
  });
  assert.equal(updated.status, "basvuruldu");
  assert.equal(updated.applicationDate, "2027-01-05");
  assert.equal(original.status, "kaydedildi");
  assert.equal(original.history, undefined);
});

test("interview events record the date and move non-rejected jobs to interview", () => {
  const updated = history.applyEvent(
    { status: "basvuruldu" },
    { id: "event-2", type: "technical_interview", date: "2027-01-10", note: "Online teknik görüşme" }
  );
  assert.equal(updated.status, "mulakat");
  assert.equal(updated.interviewDate, "2027-01-10");
});

test("rejected jobs remain rejected when a later interview entry is recorded", () => {
  const rejected = history.applyEvent(
    { status: "basvuruldu" },
    { id: "event-3", type: "rejected", date: "2027-01-11", note: "Olumsuz dönüş" }
  );
  const updated = history.applyEvent(rejected, {
    id: "event-4", type: "interview", date: "2027-01-12", note: "Import edilen eski görüşme"
  });
  assert.equal(updated.status, "red");
  assert.equal(updated.result, "rejected");
});

test("offer and acceptance events retain result notes and milestones", () => {
  const offered = history.applyEvent(
    { status: "mulakat" },
    { id: "event-5", type: "offer", date: "2027-01-15", note: "Brüt ücret ve yan haklar görüşüldü" }
  );
  const accepted = history.applyEvent(offered, {
    id: "event-6", type: "accepted", date: "2027-01-16", note: "Teklif kabul edildi"
  });
  assert.equal(offered.status, "teklif");
  assert.equal(accepted.status, "kabul");
  assert.equal(accepted.offerDate, "2027-01-15");
  assert.equal(accepted.result, "accepted");
  assert.equal(accepted.resultNote, "Teklif kabul edildi");
});

test("milestones fall back to valid legacy fields when timeline is empty", () => {
  assert.deepEqual(
    history.getMilestones({
      applicationDate: "2027-01-01",
      interviewDate: "invalid",
      offerDate: "2027-01-05",
      resultNote: "Not"
    }),
    {
      applicationDate: "2027-01-01",
      interviewDate: "",
      offerDate: "2027-01-05",
      resultNote: "Not"
    }
  );
});

test("portfolio summary counts current and historical stages safely", () => {
  const jobs = [
    { status: "basvuruldu", history: [{ id: "1", type: "applied", date: "2027-01-01", note: "" }] },
    { status: "mulakat", history: [{ id: "2", type: "interview", date: "2027-01-02", note: "" }] },
    { status: "red", history: [{ id: "3", type: "rejected", date: "2027-01-03", note: "" }] },
    { status: "yeni", history: [{ id: "4", type: "offer", date: "2027-01-04", note: "" }] },
    null
  ];
  assert.deepEqual(history.summarizeJobs(jobs), {
    jobs: 4, events: 4, applied: 3, interviewed: 1, offers: 1, accepted: 0, rejected: 1
  });
});

test("summary handles missing collections", () => {
  assert.deepEqual(history.summarizeJobs(null), {
    jobs: 0, events: 0, applied: 0, interviewed: 0, offers: 0, accepted: 0, rejected: 0
  });
});
