const test = require("node:test");
const assert = require("node:assert/strict");
const saved = require("../saved-searches.js");

function job(id, values) {
  return Object.assign({
    id,
    title: "Backend Developer",
    company: "Example Teknoloji",
    location: "İstanbul",
    summary: "Python, PostgreSQL ve Docker ile servis geliştirme",
    url: "https://jobs.example.com/" + id
  }, values || {});
}

test("normalization handles Turkish casing and accents", () => {
  assert.equal(saved.normalizeText("İSTANBUL IŞIK"), "istanbul isik");
  assert.equal(saved.normalizeText("  GÖMÜLÜ   YAZILIM "), "gomulu yazilim");
});

test("term parser splits comma and semicolon lists and removes duplicates", () => {
  assert.deepEqual(saved.parseTerms("Python, Docker; python\nSQL"), ["Python", "Docker", "SQL"]);
  assert.equal(saved.parseTerms(Array.from({ length: 20 }, (_, i) => "skill-" + i)).length, 12);
});

test("search creation requires a name and at least one criterion", () => {
  assert.equal(saved.createSearch({ name: "Backend" }, [], { id: "s1" }), null);
  assert.equal(saved.createSearch({ company: "Example" }, [], { id: "s1" }), null);
  const result = saved.createSearch({ name: "Example", company: "Example" }, [], { id: "s1" });
  assert.equal(result.id, "s1");
});

test("new saved search baselines already-known matching jobs without notifications", () => {
  const existing = [job("old"), job("other", { company: "Other" })];
  const search = saved.createSearch({
    name: "Example backend",
    company: "Example",
    position: "Backend, Platform",
    location: "İstanbul",
    skills: "Python, Go"
  }, existing, { id: "s1", now: "2026-12-31T12:00:00Z" });

  assert.deepEqual(search.knownJobIds, ["old"]);
  assert.equal(search.browserNotifications, false);
  const result = saved.evaluateNewMatches([search], existing, [], "2026-12-31T12:01:00Z");
  assert.equal(result.added.length, 0);
});

test("filled criteria are combined with AND while terms within a field use OR", () => {
  const search = saved.createSearch({
    name: "Backend / Data",
    company: "Example",
    position: "Backend, Data Engineer",
    location: "İstanbul",
    skills: "Python, Go"
  }, [], { id: "s1" });

  assert.equal(saved.matchesSearch(job("match", { title: "Data Engineer" }), search), true);
  assert.equal(saved.matchesSearch(job("wrong-company", { company: "Different" }), search), false);
  assert.equal(saved.matchesSearch(job("wrong-location", { location: "Ankara" }), search), false);
  assert.equal(saved.matchesSearch(job("wrong-skill", { summary: "Java and SQL" }), search), false);
});

test("new jobs matching a saved search create one unread notification", () => {
  const search = saved.createSearch({ name: "Python", skills: "Python" }, [job("old")], { id: "s1" });
  const result = saved.evaluateNewMatches(
    [search],
    [job("old"), job("new", { title: "Python Engineer" })],
    [],
    "2026-12-31T12:05:00Z"
  );

  assert.equal(result.added.length, 1);
  assert.equal(result.notifications.length, 1);
  assert.equal(result.notifications[0].id, "s1:new");
  assert.equal(result.notifications[0].read, false);
  assert.equal(result.notifications[0].jobId, "new");
  assert.equal(result.searches[0].knownJobIds.includes("new"), true);
});

test("re-evaluating the same feed does not duplicate notifications", () => {
  const search = saved.createSearch({ name: "Python", skills: "Python" }, [], { id: "s1" });
  const feed = [job("new", { title: "Python Engineer" })];
  const first = saved.evaluateNewMatches([search], feed, [], "2026-12-31T12:05:00Z");
  const second = saved.evaluateNewMatches(first.searches, feed, first.notifications, "2026-12-31T12:06:00Z");

  assert.equal(first.added.length, 1);
  assert.equal(second.added.length, 0);
  assert.equal(second.notifications.length, 1);
});

test("disabled searches do not match or create notifications", () => {
  const search = saved.createSearch({ name: "Python", skills: "Python" }, [], { id: "s1" });
  search.enabled = false;
  const result = saved.evaluateNewMatches([search], [job("new", { title: "Python Engineer" })], []);
  assert.equal(result.added.length, 0);
  assert.equal(saved.matchesSearch(job("new", { title: "Python Engineer" }), search), false);
});

test("notifications can be marked individually or all at once", () => {
  const notifications = [
    { id: "a", read: false },
    { id: "b", read: false }
  ];
  const oneRead = saved.markNotificationRead(notifications, "a");
  assert.equal(saved.getUnreadCount(oneRead), 1);
  const allRead = saved.markAllNotificationsRead(oneRead);
  assert.equal(saved.getUnreadCount(allRead), 0);
});

test("match count handles missing collections safely", () => {
  const search = saved.createSearch({ name: "Remote", location: "Remote" }, [], { id: "s1" });
  assert.equal(saved.getMatchCount(null, search), 0);
  assert.equal(saved.getUnreadCount(null), 0);
});

test("paused searches absorb matches silently and do not notify for backlog after reactivation", () => {
  const search = saved.createSearch({ name: "Python jobs", skills: "Python" }, [], { id: "s-paused" });
  const pausedJob = job("during-pause", { title: "Python Engineer" });
  const whilePaused = saved.evaluateNewMatches(
    [{ ...search, enabled: false }],
    [pausedJob],
    [],
    "2026-12-31T13:00:00Z"
  );

  assert.equal(whilePaused.added.length, 0);
  assert.deepEqual(whilePaused.searches[0].knownJobIds, ["during-pause"]);

  const afterReactivation = saved.evaluateNewMatches(
    [{ ...whilePaused.searches[0], enabled: true }],
    [pausedJob, job("after-reactivation", { title: "Python Developer" })],
    whilePaused.notifications,
    "2026-12-31T14:00:00Z"
  );

  assert.equal(afterReactivation.added.length, 1);
  assert.equal(afterReactivation.added[0].jobId, "after-reactivation");
  assert.equal(afterReactivation.notifications.length, 1);
});
